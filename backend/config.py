# backend/config.py
# central config for RAG backend

import os
from dotenv import load_dotenv

# load .env into process if present
load_dotenv()

#
# ---- Azure AI Search (your vector DB) ----
#
AZURE_SEARCH_ENDPOINT = "https://protoguide-westus2-srch.search.windows.net"
AZURE_SEARCH_INDEX    = "docs-index"

# API version (official long name)
AZURE_SEARCH_API_VERSION = "2024-07-01"
# alias so retriever.py still works
AZURE_SEARCH_API_VER = AZURE_SEARCH_API_VERSION

# we’ll read key from env so we don’t hardcode secrets here
AZURE_SEARCH_API_KEY  = os.getenv("AZURE_SEARCH_API_KEY")
if not AZURE_SEARCH_API_KEY:
    AZURE_SEARCH_API_KEY = os.environ.get("AZURE_SEARCH_API_KEY")


#
# ---- Azure OpenAI (your models) ----
#
AZURE_OPENAI_ENDPOINT = "https://protoguide-openai.openai.azure.com"

# embedding deployment (you already used this in ingestion)
AZURE_OPENAI_DEPLOYMENT_EMBED = "text-embedding-3-large"

# chat / answer generation deployment (from screenshot)
AZURE_OPENAI_DEPLOYMENT_CHAT = "chat-4o-mini"

# API version for embeddings / chat
AZURE_OPENAI_API_VERSION = "2024-06-01"

# key for Azure OpenAI
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
if not AZURE_OPENAI_API_KEY:
    AZURE_OPENAI_API_KEY = os.environ.get("AZURE_OPENAI_API_KEY")


#
# ---- Embedding dimensionality ----
# text-embedding-3-large returns 3072-d vectors
#
EMBED_DIM = 3072


#
# ---- basic sanity print (optional debug) ----
#
def debug_print():
    print("SEARCH ENDPOINT =", AZURE_SEARCH_ENDPOINT)
    print("SEARCH INDEX    =", AZURE_SEARCH_INDEX)
    print("SEARCH KEY set? =", bool(AZURE_SEARCH_API_KEY))
    print("EMBED MODEL     =", AZURE_OPENAI_DEPLOYMENT_EMBED)
    print("CHAT MODEL      =", AZURE_OPENAI_DEPLOYMENT_CHAT)
    print("OPENAI KEY set? =", bool(AZURE_OPENAI_API_KEY))
    print("OK config loaded ✔")


if __name__ == "__main__":
    debug_print()
