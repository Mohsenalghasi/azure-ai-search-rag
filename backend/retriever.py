import json
import requests
from typing import List, Dict, Any

import backend.config as cfg


def get_query_embedding(question: str) -> list[float]:
    """
    Call Azure OpenAI embedding deployment to embed the user question.
    Returns a vector (list of floats).
    """
    url = (
        f"{cfg.AZURE_OPENAI_ENDPOINT}"
        f"/openai/deployments/{cfg.AZURE_OPENAI_DEPLOYMENT_EMBED}/embeddings"
        f"?api-version={cfg.AZURE_OPENAI_API_VERSION}"
    )

    headers = {
        "Content-Type": "application/json",
        "api-key": cfg.AZURE_OPENAI_API_KEY,
    }

    body = {
        "input": question
    }

    r = requests.post(url, headers=headers, json=body, timeout=30)
    if not r.ok:
        raise RuntimeError(
            f"Embedding request failed ({r.status_code}): {r.text[:500]}"
        )

    data = r.json()
    return data["data"][0]["embedding"]


def search_chunks_by_vector(vector: list[float], top_k: int = 20) -> List[Dict[str, Any]]:
    """
    Ask Azure Cognitive Search for the closest chunks using vectorQueries.
    This version matches API version 2024-07-01:
      - uses vectorQueries
      - uses 'k' (not kNearestNeighborsCount)
    """

    url = (
        f"{cfg.AZURE_SEARCH_ENDPOINT}"
        f"/indexes/{cfg.AZURE_SEARCH_INDEX}/docs/search"
        f"?api-version={cfg.AZURE_SEARCH_API_VER}"
    )

    headers = {
        "Content-Type": "application/json",
        "api-key": cfg.AZURE_SEARCH_API_KEY,
    }

    body = {
        "vectorQueries": [
            {
                "kind": "vector",
                "vector": vector,
                "fields": "embedding",
                "k": top_k
            }
        ],

        # tell search which fields we want returned
        "select": "content,source,page,chunk_id",

        # we still include top for safety
        "top": top_k
    }

    r = requests.post(url, headers=headers, data=json.dumps(body), timeout=30)

    if not r.ok:
        raise RuntimeError(
            f"Search request failed ({r.status_code}): {r.text[:500]}"
        )

    data = r.json()

    results = []
    for hit in data.get("value", []):
        results.append({
            "content": hit.get("content", ""),
            "source": hit.get("source", ""),
            "page": hit.get("page", None),
            "chunk_id": hit.get("chunk_id", ""),
            "score": hit.get("@search.score", 0.0),
        })
    return results


def retrieve_chunks(question: str, top_k: int = 20) -> List[Dict[str, Any]]:
    """
    1. Embed the question with Azure OpenAI.
    2. Run vector search in Azure Search.
    3. Return the matching chunks.
    """
    vec = get_query_embedding(question)
    hits = search_chunks_by_vector(vec, top_k=top_k)
    return hits
