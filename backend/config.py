# backend/config.py
# All settings come from environment variables (or a local .env file).
# Nothing about my own Azure resources is hardcoded here, so anyone can
# point the app at their own Search and OpenAI resources.

import os
from dotenv import load_dotenv

load_dotenv()


def _get(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else value


# ---- Azure AI Search ----
AZURE_SEARCH_ENDPOINT = (_get("AZURE_SEARCH_ENDPOINT") or "").rstrip("/")
AZURE_SEARCH_INDEX = _get("AZURE_SEARCH_INDEX", "docs-index")
AZURE_SEARCH_API_VERSION = _get("AZURE_SEARCH_API_VERSION", "2024-07-01")
AZURE_SEARCH_API_KEY = _get("AZURE_SEARCH_API_KEY")

# Name of the semantic configuration on the index. The semantic ranker is
# what gives us the rerank score used by the confidence gate. Leave empty
# to run plain hybrid search with no reranking (for example on the Free tier).
AZURE_SEARCH_SEMANTIC_CONFIG = _get("AZURE_SEARCH_SEMANTIC_CONFIG", "")

# ---- Azure OpenAI ----
AZURE_OPENAI_ENDPOINT = (_get("AZURE_OPENAI_ENDPOINT") or "").rstrip("/")
AZURE_OPENAI_API_KEY = _get("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_API_VERSION = _get("AZURE_OPENAI_API_VERSION", "2024-06-01")
AZURE_OPENAI_DEPLOYMENT_EMBED = _get("AZURE_OPENAI_DEPLOYMENT_EMBED", "text-embedding-3-large")
AZURE_OPENAI_DEPLOYMENT_CHAT = _get("AZURE_OPENAI_DEPLOYMENT_CHAT", "chat-4o-mini")

# text-embedding-3-large returns 3072-d vectors
EMBED_DIM = int(_get("EMBED_DIM", "3072"))

# ---- Retrieval settings ----
# How many candidates hybrid search returns before reranking.
RETRIEVE_TOP_K = int(_get("RETRIEVE_TOP_K", "20"))
# How many chunks go into the prompt after reranking.
CONTEXT_TOP_N = int(_get("CONTEXT_TOP_N", "5"))
# Semantic ranker scores run from 0 to 4. 2.4 raw is 0.6 normalised.
# If the best chunk scores below this, we refuse instead of guessing.
MIN_RERANK_SCORE = float(_get("MIN_RERANK_SCORE", "2.4"))


def missing_settings() -> list[str]:
    """Names of required settings that are not set. Used at startup."""
    required = {
        "AZURE_SEARCH_ENDPOINT": AZURE_SEARCH_ENDPOINT,
        "AZURE_SEARCH_API_KEY": AZURE_SEARCH_API_KEY,
        "AZURE_OPENAI_ENDPOINT": AZURE_OPENAI_ENDPOINT,
        "AZURE_OPENAI_API_KEY": AZURE_OPENAI_API_KEY,
    }
    return [name for name, value in required.items() if not value]


if __name__ == "__main__":
    print("Search endpoint :", AZURE_SEARCH_ENDPOINT or "(not set)")
    print("Search index    :", AZURE_SEARCH_INDEX)
    print("Semantic config :", AZURE_SEARCH_SEMANTIC_CONFIG or "(off)")
    print("Chat deployment :", AZURE_OPENAI_DEPLOYMENT_CHAT)
    print("Missing         :", ", ".join(missing_settings()) or "nothing")
