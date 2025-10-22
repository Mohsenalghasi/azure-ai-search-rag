# --- stdlib ---
import os, io, json, uuid, logging, argparse
from typing import List, Tuple
from pathlib import Path

# --- third-party ---
from dotenv import load_dotenv
import requests
from pypdf import PdfReader

# ---------------------------------------------------------------------
# Load .env early and bind ENV
# ---------------------------------------------------------------------
load_dotenv()
ENV = os.environ

# ---------------- Required env & defaults ----------------
# Azure AI Search
SEARCH_ENDPOINT  = (ENV.get("AZURE_SEARCH_ENDPOINT") or "").rstrip("/")
SEARCH_API_KEY   = ENV.get("AZURE_SEARCH_API_KEY") or ENV.get("AZURE_SEARCH_ADMIN_KEY")
SEARCH_INDEX     = ENV.get("AZURE_SEARCH_INDEX", "docs-index")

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
    from azure.storage.blob import BlobServiceClient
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
def pdf_pages(pdf_bytes: bytes) -> List[Tuple[int, str]]:
    pages = []
    try:
        r = PdfReader(io.BytesIO(pdf_bytes))
        for i, p in enumerate(r.pages, start=1):
            try:
                pages.append((i, p.extract_text() or ""))
            except Exception:
                pages.append((i, ""))  # preserve numbering
    except Exception as e:
        log.warning(f"PDF parse failed: {e}")
    return pages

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
        chunks.append(enc.decode(toks[s:e]))
        if e == L:
            break
        s = max(0, e - overlap)
    return chunks

# ---------------- Embeddings & Search ----------------
def embed_texts(texts: List[str]) -> List[List[float]]:
    url = f"{AOAI_ENDPOINT}/openai/deployments/{AOAI_DEPLOYMENT}/embeddings?api-version={AOAI_API_VERSION}"
    headers = {"Content-Type": "application/json", "api-key": AOAI_API_KEY}
    out: List[List[float]] = []
    for i in range(0, len(texts), BATCH_EMB):
        batch = texts[i:i+BATCH_EMB]
        r = requests.post(url, headers=headers, json={"input": batch}, timeout=120)
        try:
            r.raise_for_status()
        except Exception:
            log.error("Embedding call failed: %s", r.text[:1500])
            raise
        data = r.json()
        out.extend([d["embedding"] for d in data["data"]])
    return out

def ensure_index():
    """Create Search index if it doesn't exist (Azure AI Search 2024-07-01)."""
    ix_url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}?api-version=2024-07-01"
    headers = {"api-key": SEARCH_API_KEY}
    r = requests.get(ix_url, headers=headers)
    if r.status_code == 200:
        log.info("Search index '%s' exists.", SEARCH_INDEX)
        return
    if r.status_code not in (404, 400):
        r.raise_for_status()

    log.info("Creating search index '%s'...", SEARCH_INDEX)
    create_url = f"{SEARCH_ENDPOINT}/indexes?api-version=2024-07-01"
    headers = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    body = {
        "name": SEARCH_INDEX,
        "fields": [
            {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "content", "type": "Edm.String", "searchable": True, "retrievable": True},

            # MUST be searchable=True for 2024-07-01
            {"name": "embedding", "type": "Collection(Edm.Single)",
             "searchable": True, "retrievable": False,
             "dimensions": EMBED_DIM, "vectorSearchProfile": "vprofile"},

            {"name": "source", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "doc_type", "type": "Edm.String", "filterable": True, "retrievable": True},
            {"name": "page", "type": "Edm.Int32", "filterable": True, "retrievable": True},
            {"name": "chunk_id", "type": "Edm.String", "filterable": True, "retrievable": True}
        ],
        "vectorSearch": {
            "algorithms": [
                {"name": "halgo", "kind": "hnsw",
                 "hnswParameters": {"m": 4, "efConstruction": 400, "efSearch": 500, "metric": "cosine"}}
            ],
            "profiles": [{"name": "vprofile", "algorithm": "halgo"}]
            # NOTE: your service rejects a "queries" block in 2024-07-01, so we omit it
        }
    }

    cr = requests.post(create_url, headers=headers, data=json.dumps(body), timeout=120)
    if not cr.ok:
        print("\n=== CREATE-INDEX ERROR (full body) ===")
        print(cr.text)
        print("======================================\n")
        cr.raise_for_status()
    log.info("Index created.")

def upsert_docs(docs: List[dict]):
    """Upload documents to the search index."""
    url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}/docs/index?api-version=2024-07-01"
    headers = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    payload = {"value": docs}
    r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=120)
    try:
        r.raise_for_status()
    except Exception:
        print("\n=== UPSERT ERROR (full body) ===")
        print(r.text)
        print("================================\n")
        raise

# ---------------- Ingestion flow ----------------
def process_pdf_bytes(name: str, pdf_bytes: bytes) -> int:
    pages = pdf_pages(pdf_bytes)
    actions = []
    for page_num, text in pages:
        for j, chunk in enumerate(chunk_text(text), start=1):
            if not chunk.strip():
                continue
            actions.append({
                "@search.action": "mergeOrUpload",
                "id": str(uuid.uuid4()),
                "content": chunk,
                "embedding": [],
                "source": name,
                "dept": None, "unit": None, "doc_type": "pdf",
                "version": None, "security_level": None,
                "page": int(page_num),
                "chunk_id": f"{name}#p{page_num}#{j}"
            })

    if not actions:
        log.info("No text found in %s", name)
        return 0

    texts = [d["content"] for d in actions]
    vecs  = embed_texts(texts)

    for v in vecs:
        if len(v) != EMBED_DIM:
            raise ValueError(f"Embedding dimension mismatch (got {len(v)}, expected {EMBED_DIM}). "
                             "Set EMBED_DIM in .env to match your embedding deployment.")

    for d, v in zip(actions, vecs):
        d["embedding"] = v

    for i in range(0, len(actions), BATCH_UPSERT):
        upsert_docs(actions[i:i+BATCH_UPSERT])
        log.info("%s: upserted %d/%d", name, min(i+BATCH_UPSERT, len(actions)), len(actions))

    return len(actions)

def process_from_blob(prefix: str = "", only: str = "") -> int:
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
            total += process_pdf_bytes(n, pdf)
        except Exception as e:
            log.error("Failed %s: %s", n, e)
    return total

def process_from_local(folder: str) -> int:
    p = Path(folder)
    pdfs = list(p.glob("*.pdf"))
    total = 0
    for f in pdfs:
        try:
            pdf = f.read_bytes()
            total += process_pdf_bytes(f.name, pdf)
        except Exception as e:
            log.error("Failed %s: %s", f.name, e)
    return total

# ---------------- Main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", default="", help="ingest PDFs from a local folder (skip Blob)")
    ap.add_argument("--prefix", default="", help="only blobs with this prefix (Blob mode)")
    ap.add_argument("--only",   default="", help="ingest exactly this blob name (Blob mode)")
    args = ap.parse_args()

    log.info("Ensuring index: %s", SEARCH_INDEX)
    ensure_index()

    if args.local:
        total = process_from_local(args.local)
    else:
        total = process_from_blob(prefix=args.prefix, only=args.only)

    log.info("Done. Total chunks indexed: %d", total)

if __name__ == "__main__":
    main()
