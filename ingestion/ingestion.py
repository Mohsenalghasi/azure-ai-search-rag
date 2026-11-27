# ingestion/ingestion.py
# Improved pipeline: robust PDF extraction (pdfminer -> pypdf -> optional OCR), vector embed, and Azure AI Search upsert.

# --- stdlib ---
import os, io, json, uuid, logging, argparse, time, math
from typing import List, Tuple
from pathlib import Path

# --- third-party ---
from dotenv import load_dotenv
import requests

# Try to reduce noisy PDF warnings
import warnings
warnings.filterwarnings("ignore")

# ---------------------------------------------------------------------
# Load .env early
# ---------------------------------------------------------------------
load_dotenv()
ENV = os.environ

# ---------------- Required env & defaults ----------------
# Azure AI Search
SEARCH_ENDPOINT  = (ENV.get("AZURE_SEARCH_ENDPOINT") or "").rstrip("/")
SEARCH_API_KEY   = ENV.get("AZURE_SEARCH_API_KEY") or ENV.get("AZURE_SEARCH_ADMIN_KEY")
SEARCH_INDEX     = ENV.get("AZURE_SEARCH_INDEX", "docs-index")
SEARCH_API_VER   = ENV.get("AZURE_SEARCH_API_VERSION", "2024-07-01")

# Azure OpenAI (embeddings)
AOAI_ENDPOINT    = (ENV.get("AZURE_OPENAI_ENDPOINT") or "").rstrip("/")
AOAI_API_KEY     = ENV.get("AZURE_OPENAI_API_KEY")
AOAI_DEPLOYMENT  = ENV.get("AZURE_OPENAI_DEPLOYMENT_EMBED")   # deployment NAME
AOAI_API_VERSION = ENV.get("AZURE_OPENAI_API_VERSION", "2024-06-01")

# Storage (optional — only if you ingest from Blob)
STORAGE_ACCOUNT       = ENV.get("AZURE_STORAGE_ACCOUNT")
BLOB_CONTAINER        = ENV.get("AZURE_BLOB_CONTAINER", "docs")
STORAGE_CONN_STRING   = ENV.get("AZURE_STORAGE_CONNECTION_STRING")
STORAGE_ACCOUNT_KEY   = ENV.get("AZURE_STORAGE_KEY")
BLOB_SAS              = ENV.get("AZURE_BLOB_SAS")  # starts with ?sv=...

# Chunking & batching
CHUNK_TOKENS   = int(ENV.get("INGEST_CHUNK_TOKENS", "900"))
OVERLAP        = int(ENV.get("INGEST_OVERLAP_TOKENS", "120"))
BATCH_EMB      = int(ENV.get("INGEST_EMB_BATCH", "16"))
BATCH_UPSERT   = int(ENV.get("INGEST_UPSERT_BATCH", "500"))

# Embedding dimensions: text-embedding-3-large = 3072; text-embedding-3-small = 1536
EMBED_DIM      = int(ENV.get("EMBED_DIM", "3072"))

# Misc
MIN_CHARS      = int(ENV.get("INGEST_MIN_CHARS", "20"))   # skip tiny chunks
RETRY_MAX      = int(ENV.get("INGEST_RETRY_MAX", "3"))
RETRY_BACKOFF  = float(ENV.get("INGEST_RETRY_BACKOFF", "1.8"))

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("ingest")

# ---------------- Validate required env ----------------
def _require(name: str, val: str):
    if not val:
        raise RuntimeError(f"Missing env: {name}. Put it in your .env")
    return val

_require("AZURE_SEARCH_ENDPOINT", SEARCH_ENDPOINT)
_require("AZURE_SEARCH_API_KEY (or AZURE_SEARCH_ADMIN_KEY)", SEARCH_API_KEY)
_require("AZURE_OPENAI_ENDPOINT", AOAI_ENDPOINT)
_require("AZURE_OPENAI_API_KEY", AOAI_API_KEY)
_require("AZURE_OPENAI_DEPLOYMENT_EMBED", AOAI_DEPLOYMENT)

# ---------------- Storage helpers ----------------
def get_blob_service_client():
    """Return BlobServiceClient if any blob auth was provided; else None (local mode)."""
    try:
        from azure.storage.blob import BlobServiceClient
    except Exception:
        return None

    if STORAGE_CONN_STRING:
        return BlobServiceClient.from_connection_string(STORAGE_CONN_STRING)
    if STORAGE_ACCOUNT and BLOB_SAS:
        url = f"https://{STORAGE_ACCOUNT}.blob.core.windows.net{BLOB_SAS}"
        return BlobServiceClient(account_url=url)
    if STORAGE_ACCOUNT and STORAGE_ACCOUNT_KEY:
        return BlobServiceClient(
            account_url=f"https://{STORAGE_ACCOUNT}.blob.core.windows.net/",
            credential=STORAGE_ACCOUNT_KEY
        )
    return None

def list_pdf_blobs(blob_client) -> List[str]:
    return [b.name for b in blob_client.get_container_client(BLOB_CONTAINER).list_blobs()
            if b.name.lower().endswith(".pdf")]

def download_blob_bytes(blob_client, name: str) -> bytes:
    bc = blob_client.get_blob_client(BLOB_CONTAINER, name)
    return bc.download_blob().readall()

# ---------------- PDF & chunking ----------------
def pdf_pages(pdf_bytes: bytes, use_ocr: bool = False) -> List[Tuple[int, str]]:
    """
    Extract per-page text:
      1) pdfminer.six (best for complex text PDFs)
      2) pypdf fallback
      3) optional OCR (image/scanned PDFs)
    """
    pages: List[Tuple[int, str]] = []

    # A) pdfminer.six
    try:
        from io import BytesIO
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer
        for i, page_layout in enumerate(extract_pages(BytesIO(pdf_bytes)), start=1):
            chunks = []
            for elem in page_layout:
                if isinstance(elem, LTTextContainer):
                    t = elem.get_text() or ""
                    if t.strip():
                        chunks.append(t)
            pages.append((i, "\n".join(chunks)))
    except Exception as e:
        log.warning(f"pdfminer failed ({e}); will try pypdf")

    # B) pypdf fallback if needed/empty
    if not pages or all(not txt.strip() for _, txt in pages):
        try:
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(pdf_bytes))
            pages = []
            for i, p in enumerate(r.pages, start=1):
                try:
                    pages.append((i, p.extract_text() or ""))
                except Exception:
                    pages.append((i, ""))  # preserve numbering
        except Exception as e2:
            log.warning(f"pypdf failed ({e2}); will try OCR if enabled")

    # C) OCR (optional) only if still empty or mostly empty
    if use_ocr and (not pages or all(not (txt or "").strip() for _, txt in pages)):
        try:
            import pytesseract
            from pdf2image import convert_from_bytes
            imgs = convert_from_bytes(pdf_bytes, dpi=200)
            pages = []
            for i, img in enumerate(imgs, start=1):
                text = pytesseract.image_to_string(img) or ""
                pages.append((i, text))
        except Exception as e3:
            log.warning(f"OCR fallback failed: {e3}")

    return pages or []

def chunk_text(text: str, max_tokens=CHUNK_TOKENS, overlap=OVERLAP) -> List[str]:
    import tiktoken
    enc = tiktoken.get_encoding("cl100k_base")
    toks = enc.encode(text or "")
    if not toks:
        return []
    chunks, s = [], 0
    L = len(toks)
    while s < L:
        e = min(L, s + max_tokens)
        chunk = enc.decode(toks[s:e])
        chunks.append(chunk)
        if e == L:
            break
        s = max(0, e - overlap)
    return chunks

# ---------------- Requests with simple retries ----------------
def _with_retries(fn, what: str):
    delay = 1.0
    for attempt in range(1, RETRY_MAX + 1):
        try:
            return fn()
        except Exception as e:
            if attempt == RETRY_MAX:
                log.error("%s failed after %d attempts: %s", what, attempt, e)
                raise
            log.warning("%s failed (attempt %d/%d): %s; retrying in %.1fs",
                        what, attempt, RETRY_MAX, str(e)[:200], delay)
            time.sleep(delay)
            delay *= RETRY_BACKOFF

# ---------------- Embeddings & Search ----------------
def embed_texts(texts: List[str]) -> List[List[float]]:
    url = f"{AOAI_ENDPOINT}/openai/deployments/{AOAI_DEPLOYMENT}/embeddings?api-version={AOAI_API_VERSION}"
    headers = {"Content-Type": "application/json", "api-key": AOAI_API_KEY}
    out: List[List[float]] = []
    for i in range(0, len(texts), BATCH_EMB):
        batch = texts[i:i+BATCH_EMB]

        def _do():
            r = requests.post(url, headers=headers, json={"input": batch}, timeout=120)
            if not r.ok:
                # Log a useful slice of the problem for debugging
                raise RuntimeError(f"Embedding HTTP {r.status_code}: {r.text[:600]}")
            data = r.json()
            return [d["embedding"] for d in data["data"]]

        vecs = _with_retries(_do, "Embedding batch")
        out.extend(vecs)

    return out

def ensure_index():
    """Create Search index if it doesn't exist (Azure AI Search >= 2024-07-01)."""
    ix_url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}?api-version={SEARCH_API_VER}"
    headers = {"api-key": SEARCH_API_KEY}
    r = requests.get(ix_url, headers=headers)
    if r.status_code == 200:
        log.info("Search index '%s' exists.", SEARCH_INDEX)
        return
    if r.status_code not in (404, 400):
        r.raise_for_status()

    log.info("Creating search index '%s'...", SEARCH_INDEX)
    create_url = f"{SEARCH_ENDPOINT}/indexes?api-version={SEARCH_API_VER}"
    headers = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    body = {
        "name": SEARCH_INDEX,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True, "sortable": True},
            {"name": "content", "type": "Edm.String", "searchable": True, "retrievable": True, "stored": True},

            # Vector field must be searchable=True for 2024-07-01
            {"name": "embedding", "type": "Collection(Edm.Single)",
             "searchable": True, "retrievable": False, "stored": True,
             "dimensions": EMBED_DIM, "vectorSearchProfile": "vprofile"},

            {"name": "source", "type": "Edm.String", "searchable": True, "filterable": True, "retrievable": True, "sortable": True, "stored": True},
            {"name": "doc_type", "type": "Edm.String", "searchable": True, "filterable": True, "retrievable": True, "sortable": True, "stored": True},
            {"name": "page", "type": "Edm.Int32", "searchable": False, "filterable": True, "retrievable": True, "sortable": True, "stored": True},
            {"name": "chunk_id", "type": "Edm.String", "searchable": True, "filterable": True, "retrievable": True, "sortable": True, "stored": True}
        ],
        "vectorSearch": {
            "algorithms": [
                {"name": "halgo", "kind": "hnsw",
                 "hnswParameters": {"m": 4, "efConstruction": 400, "efSearch": 500, "metric": "cosine"}}
            ],
            "profiles": [{"name": "vprofile", "algorithm": "halgo"}]
        },
        # Semantic ranker config, used by backend/reranker.py.
        # Needs Basic tier or higher with the semantic ranker enabled.
        "semantic": {
            "configurations": [{
                "name": "default",
                "prioritizedFields": {"prioritizedContentFields": [{"fieldName": "content"}]}
            }]
        }
    }

    def _do():
        cr = requests.post(create_url, headers=headers, data=json.dumps(body), timeout=120)
        if not cr.ok:
            raise RuntimeError(f"Create-index HTTP {cr.status_code}: {cr.text[:800]}")
        return True

    _with_retries(_do, "Create index")
    log.info("Index created.")

def upsert_docs(docs: List[dict]):
    """Upload documents to the search index."""
    url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}/docs/index?api-version={SEARCH_API_VER}"
    headers = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    payload = {"value": docs}

    def _do():
        r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=120)
        if not r.ok:
            raise RuntimeError(f"Upsert HTTP {r.status_code}: {r.text[:800]}")
        return True

    _with_retries(_do, "Upsert batch")

# ---------------- Ingestion flow ----------------
def process_pdf_bytes(name: str, pdf_bytes: bytes, use_ocr: bool = False) -> int:
    pages = pdf_pages(pdf_bytes, use_ocr=use_ocr)
    actions = []
    empty_pages = 0

    for page_num, text in pages:
        if not (text or "").strip():
            empty_pages += 1
        for j, chunk in enumerate(chunk_text(text), start=1):
            if not chunk or len(chunk.strip()) < MIN_CHARS:
                continue
            actions.append({
                "@search.action": "mergeOrUpload",
                "id": str(uuid.uuid4()),
                "content": chunk,
                "embedding": [],  # to fill later
                "source": name,
                "doc_type": "pdf",
                "page": int(page_num),
                "chunk_id": f"{name}#p{page_num}#{j}"
            })

    if empty_pages:
        log.info("Empty pages in %s: %d", name, empty_pages)
    if not actions:
        log.info("No text found in %s", name)
        return 0

    texts = [d["content"] for d in actions]
    vecs  = embed_texts(texts)

    # Sanity check dims
    for v in vecs:
        if len(v) != EMBED_DIM:
            raise ValueError(
                f"Embedding dimension mismatch (got {len(v)}, expected {EMBED_DIM}). "
                "Set EMBED_DIM in .env to match your embedding deployment."
            )

    for d, v in zip(actions, vecs):
        d["embedding"] = v

    for i in range(0, len(actions), BATCH_UPSERT):
        upsert_docs(actions[i:i+BATCH_UPSERT])
        log.info("%s: upserted %d/%d", name, min(i+BATCH_UPSERT, len(actions)), len(actions))

    return len(actions)

def process_from_blob(prefix: str = "", only: str = "", use_ocr: bool = False) -> int:
    bsc = get_blob_service_client()
    if not bsc:
        raise RuntimeError(
            "No Blob credentials found. Provide AZURE_STORAGE_CONNECTION_STRING OR "
            "(AZURE_STORAGE_ACCOUNT + AZURE_STORAGE_KEY) OR (AZURE_STORAGE_ACCOUNT + AZURE_BLOB_SAS)."
        )
    names = list_pdf_blobs(bsc)
    if prefix:
        names = [n for n in names if n.startswith(prefix)]
    if only:
        names = [only] if only in names else []
    total = 0
    for n in names:
        try:
            pdf = download_blob_bytes(bsc, n)
            total += process_pdf_bytes(n, pdf, use_ocr=use_ocr)
        except Exception as e:
            log.error("Failed %s: %s", n, e)
    return total

def process_from_local(folder: str, use_ocr: bool = False) -> int:
    p = Path(folder)
    pdfs = list(p.rglob("*.pdf"))  # recurse into subfolders
    if not pdfs:
        log.info("No PDFs found under %s", p)
        return 0
    total = 0
    for f in pdfs:
        try:
            pdf = f.read_bytes()
            total += process_pdf_bytes(f.name, pdf, use_ocr=use_ocr)
        except Exception as e:
            log.error("Failed %s: %s", f, e)
    return total

# ---------------- Main ----------------
def main():
    global MIN_CHARS   # ✅ move this line to the very top of the function

    ap = argparse.ArgumentParser()
    ap.add_argument("--local", default="", help="ingest PDFs from a local folder (recursive)")
    ap.add_argument("--prefix", default="", help="only blobs with this prefix (Blob mode)")
    ap.add_argument("--only",   default="", help="ingest exactly this blob name (Blob mode)")
    ap.add_argument("--ocr", action="store_true", help="enable OCR fallback for scanned PDFs")
    ap.add_argument("--min-chars", type=int, default=MIN_CHARS, help="drop chunks shorter than this")
    args = ap.parse_args()

    MIN_CHARS = args.min_chars

    log.info("Ensuring index: %s", SEARCH_INDEX)
    ensure_index()

    if args.local:
        total = process_from_local(args.local, use_ocr=args.ocr)
    else:
        total = process_from_blob(prefix=args.prefix, only=args.only, use_ocr=args.ocr)

    log.info("Done. Total chunks indexed: %d", total)


if __name__ == "__main__":
    main()
