from dotenv import load_dotenv
import os, json, requests, pathlib, time

load_dotenv(pathlib.Path(".env").resolve(), override=True)

endpoint = os.environ["AZURE_SEARCH_ENDPOINT"].rstrip("/")
key      = os.environ["AZURE_SEARCH_API_KEY"]
index    = os.environ.get("AZURE_SEARCH_INDEX","docs-index")
EMBED_DIM= int(os.environ.get("EMBED_DIM","3072"))

def delete_index():
    url = f"{endpoint}/indexes/{index}?api-version=2024-07-01"
    r = requests.delete(url, headers={"api-key": key})
    print("DELETE:", r.status_code, r.text or "")
    time.sleep(1)

def try_create(name, body):
    print("\n=== TRY:", name, "===")
    url = f"{endpoint}/indexes?api-version=2024-07-01"
    r = requests.post(url, headers={"api-key": key, "Content-Type":"application/json"},
                      data=json.dumps(body))
    print("STATUS:", r.status_code)
    print("RESPONSE:", r.text)
    return r.ok

# Minimal common fields
fields = [
    {"name":"id","type":"Edm.String","key":True,"filterable":True},
    {"name":"content","type":"Edm.String","searchable":True,"retrievable":True},

    # Vector must be searchable=True in 2024-07-01
    {"name":"embedding","type":"Collection(Edm.Single)","searchable":True,
     "retrievable":False,"dimensions":EMBED_DIM,"vectorSearchProfile":"vprofile"},

    {"name":"source","type":"Edm.String","filterable":True,"retrievable":True},
    {"name":"doc_type","type":"Edm.String","filterable":True,"retrievable":True},
    {"name":"page","type":"Edm.Int32","filterable":True,"retrievable":True},
    {"name":"chunk_id","type":"Edm.String","filterable":True,"retrievable":True}
]

# Variant A: hnswParameters + queries
body_A = {
  "name": index,
  "fields": fields,
  "vectorSearch": {
    "algorithms": [
      {"name":"halgo","kind":"hnsw",
       "hnswParameters":{"m":4,"efConstruction":400,"efSearch":500,"metric":"cosine"}}
    ],
    "profiles": [{"name":"vprofile","algorithm":"halgo"}],
    "queries":  [{"name":"vquery","kind":"vector"}]
  }
}

# Variant B: hnswParameters, but NO queries
body_B = {
  "name": index,
  "fields": fields,
  "vectorSearch": {
    "algorithms": [
      {"name":"halgo","kind":"hnsw",
       "hnswParameters":{"m":4,"efConstruction":400,"efSearch":500,"metric":"cosine"}}
    ],
    "profiles": [{"name":"vprofile","algorithm":"halgo"}]
  }
}

# Variant C: NO hnswParameters (some older deployments require defaults only)
body_C = {
  "name": index,
  "fields": fields,
  "vectorSearch": {
    "algorithms": [
      {"name":"halgo","kind":"hnsw"}  # no parameters block
    ],
    "profiles": [{"name":"vprofile","algorithm":"halgo"}]
  }
}

# Start clean
delete_index()

# Try A, then B, then C
if not try_create("Variant A (hnswParameters + queries)", body_A):
    if not try_create("Variant B (hnswParameters, no queries)", body_B):
        try_create("Variant C (no hnswParameters)", body_C)
