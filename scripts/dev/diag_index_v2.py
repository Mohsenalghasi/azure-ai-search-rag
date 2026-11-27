from dotenv import load_dotenv
import os, json, requests, pathlib
load_dotenv(pathlib.Path(".env").resolve(), override=True)

endpoint=os.getenv("AZURE_SEARCH_ENDPOINT").strip().rstrip("/")
key=os.getenv("AZURE_SEARCH_API_KEY") or os.getenv("AZURE_SEARCH_ADMIN_KEY")
index=os.getenv("AZURE_SEARCH_INDEX","docs-index")
EMBED_DIM=int(os.getenv("EMBED_DIM","3072"))

body = {
    "name": index,
    "fields": [
        {"name": "id", "type": "Edm.String", "key": True, "filterable": True},
        {"name": "content", "type": "Edm.String", "searchable": True, "retrievable": True},
        {"name": "embedding", "type": "Collection(Edm.Single)", "searchable": False, "retrievable": False,
         "dimensions": EMBED_DIM, "vectorSearchProfile": "vprofile"},
        {"name": "source", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "dept", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "unit", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "doc_type", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "version", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "security_level", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "page", "type": "Edm.Int32", "searchable": False, "filterable": True, "retrievable": True},
        {"name": "chunk_id", "type": "Edm.String", "searchable": False, "filterable": True, "retrievable": True}
    ],
    "vectorSearch": {
        "algorithms": [
            {"name": "halgo", "kind": "hnsw",
             "hnswParameters": {"m": 4, "efConstruction": 400, "efSearch": 500, "metric": "cosine"}}
        ],
        "profiles": [
            {"name": "vprofile", "algorithm": "halgo"}
        ]
    }
}

url = f"{endpoint}/indexes?api-version=2024-07-01"
r = requests.post(url, headers={"api-key": key, "Content-Type": "application/json"}, data=json.dumps(body))
print("STATUS:", r.status_code)
print("RESPONSE:", r.text)
