from dotenv import load_dotenv
import os, json, requests, pathlib

# load .env from project root
load_dotenv(pathlib.Path(".env").resolve(), override=True)

endpoint = os.environ["AZURE_SEARCH_ENDPOINT"].rstrip("/")
key      = os.environ["AZURE_SEARCH_API_KEY"]
index    = os.environ.get("AZURE_SEARCH_INDEX", "docs-index")
EMBED_DIM= int(os.environ.get("EMBED_DIM", "3072"))

body = {
  "name": index,
  "fields": [
    {"name":"id","type":"Edm.String","key":True,"filterable":True},
    {"name":"content","type":"Edm.String","searchable":True,"retrievable":True},

    # IMPORTANT: in API 2024-07-01, vector fields MUST be searchable=True
    {"name":"embedding","type":"Collection(Edm.Single)","searchable":True,
     "retrievable":False,"dimensions":EMBED_DIM,"vectorSearchProfile":"vprofile"},

    {"name":"source","type":"Edm.String","filterable":True,"retrievable":True}
  ],
  "vectorSearch": {
    "algorithms": [
      {"name":"halgo","kind":"hnsw",
       "hnswParameters":{"m":4,"efConstruction":400,"efSearch":500,"metric":"cosine"}}
    ],
    "profiles": [{"name":"vprofile","algorithm":"halgo"}],
    "queries":  [{"name":"vquery","kind":"vector"}]
  }
}

url = f"{endpoint}/indexes?api-version=2024-07-01"
r = requests.post(url, headers={"api-key": key, "Content-Type": "application/json"},
                  data=json.dumps(body))
print("STATUS:", r.status_code)
print("RESPONSE:", r.text)
