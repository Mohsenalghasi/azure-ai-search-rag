# backend/retriever.py
# Gets candidate chunks from Azure AI Search.
#
# Default mode is hybrid: one request that runs BM25 keyword search on
# `content` and vector search on `embedding`. Azure fuses the two lists
# with Reciprocal Rank Fusion (RRF) on the server side.
#
# Why hybrid: vector search alone missed exact terms like tag numbers and
# part codes ("P-101A", "API 610"). Keyword search catches those, vectors
# catch paraphrased questions.

from typing import Any, Literal

import requests

import backend.config as cfg

Mode = Literal["hybrid", "vector", "keyword"]
TIMEOUT_SECONDS = 30


def get_query_embedding(question: str) -> list[float]:
    """Embed the question with the Azure OpenAI embedding deployment."""
    url = (
        f"{cfg.AZURE_OPENAI_ENDPOINT}/openai/deployments/"
        f"{cfg.AZURE_OPENAI_DEPLOYMENT_EMBED}/embeddings"
        f"?api-version={cfg.AZURE_OPENAI_API_VERSION}"
    )
    headers = {"Content-Type": "application/json", "api-key": cfg.AZURE_OPENAI_API_KEY}

    r = requests.post(url, headers=headers, json={"input": question}, timeout=TIMEOUT_SECONDS)
    if not r.ok:
        raise RuntimeError(f"Embedding request failed ({r.status_code}): {r.text[:300]}")
    return r.json()["data"][0]["embedding"]


def build_search_body(
    question: str,
    vector: list[float] | None,
    top_k: int,
    mode: Mode,
    semantic_config: str,
) -> dict[str, Any]:
    """Build the request body for the Search REST API (2024-07-01).

    Kept separate from the HTTP call so it can be unit tested.
    """
    body: dict[str, Any] = {
        "select": "content,source,page,chunk_id",
        "top": top_k,
    }

    if mode in ("hybrid", "keyword"):
        body["search"] = question
    if mode in ("hybrid", "vector"):
        if vector is None:
            raise ValueError(f"mode '{mode}' needs a query vector")
        body["vectorQueries"] = [
            {"kind": "vector", "vector": vector, "fields": "embedding", "k": top_k}
        ]

    # The semantic ranker needs query text, so it only applies when we send "search".
    if semantic_config and "search" in body:
        body["queryType"] = "semantic"
        body["semanticConfiguration"] = semantic_config

    return body


def parse_hits(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Turn the raw search response into simple dicts."""
    hits = []
    for hit in data.get("value", []):
        hits.append({
            "content": hit.get("content", ""),
            "source": hit.get("source", ""),
            "page": hit.get("page"),
            "chunk_id": hit.get("chunk_id", ""),
            # RRF score in hybrid mode, BM25 or cosine score otherwise
            "score": hit.get("@search.score", 0.0),
            # Only present when the semantic ranker ran (0 to 4)
            "rerank_score": hit.get("@search.rerankerScore"),
        })
    return hits


def retrieve_chunks(question: str, top_k: int | None = None, mode: Mode = "hybrid") -> list[dict[str, Any]]:
    """Return up to top_k candidate chunks for the question."""
    top_k = top_k or cfg.RETRIEVE_TOP_K
    vector = get_query_embedding(question) if mode != "keyword" else None
    body = build_search_body(question, vector, top_k, mode, cfg.AZURE_SEARCH_SEMANTIC_CONFIG)

    url = (
        f"{cfg.AZURE_SEARCH_ENDPOINT}/indexes/{cfg.AZURE_SEARCH_INDEX}"
        f"/docs/search?api-version={cfg.AZURE_SEARCH_API_VERSION}"
    )
    headers = {"Content-Type": "application/json", "api-key": cfg.AZURE_SEARCH_API_KEY}

    r = requests.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    if not r.ok:
        raise RuntimeError(f"Search request failed ({r.status_code}): {r.text[:300]}")
    return parse_hits(r.json())
