# ProtoGuide: RAG assistant for engineering documents

Ask a question about a set of engineering PDFs and get an answer with page citations, or a clear "not found" when the documents don't cover it.

I built this on my own Azure subscription to learn the Azure RAG stack end to end: ingestion, hybrid search, reranking, a confidence gate, an API and a small React UI. It is a personal project, not a production system.

## How it works

```
PDFs (Blob or local folder)
   │  ingestion/ingestion.py: extract text (pdfminer, pypdf, optional OCR),
   │  chunk (~900 tokens, 120 overlap), embed, upload
   ▼
Azure AI Search index  (content + 3072-d embedding + source/page)
   │
   │  backend/retriever.py   hybrid query: BM25 on content + vector on embedding,
   │                         fused by Azure with Reciprocal Rank Fusion
   │  backend/reranker.py    order by semantic ranker score (0 to 4)
   │  backend/qa_pipeline.py refuse if best score < 2.4, else build context
   │  backend/answerer.py    GPT-4o-mini answers only from context, with [file.pdf pN]
   ▼
FastAPI  POST /api/ask  ──►  React + Vite frontend
```

### Why these choices

- **Hybrid instead of vector only.** Vector search missed exact strings like tag numbers and standard codes. BM25 finds those, vectors find paraphrased questions. Azure does both in one request, so there is no second service to run.
- **Semantic ranker for reranking.** It is a cross-encoder hosted by Azure, so I get a better relevance score without hosting a model myself. It needs Basic tier or higher.
- **Confidence gate.** If the best reranked chunk scores below 2.4 (0.6 normalised), the API returns "not found" and the LLM is never called. For maintenance and safety questions a wrong confident answer is worse than no answer. The threshold is set in `.env` (`MIN_RERANK_SCORE`).

## Run it

You need an Azure AI Search service (Basic or higher for reranking) and an Azure OpenAI resource with an embedding and a chat deployment.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # then fill in your values

# 1. index some PDFs
python ingestion/ingestion.py --local ./data/pdfs

# 2. start the API
uvicorn backend.server:app --reload

# 3. start the UI (another terminal)
cd frontend && npm install && npm run dev
```

Quick test from the command line:

```bash
PYTHONPATH=. python -m backend.qa_pipeline "How do I isolate the pump before maintenance?"
```

If your index was created before the semantic config was added, add a semantic configuration named `default` (prioritised content field: `content`) in the portal, or leave `AZURE_SEARCH_SEMANTIC_CONFIG` empty to run hybrid search without reranking.

## Tests

```bash
PYTHONPATH=. pytest -q
```

The tests mock all Azure calls, so they run without keys. GitHub Actions runs them on every push, and also builds the frontend.

## Evaluation

`scripts/eval_retrieval.py` compares vector only, hybrid, and hybrid plus rerank on a labelled question set and reports Recall@k and MRR@k:

```bash
PYTHONPATH=. python scripts/eval_retrieval.py eval/questions.jsonl --k 5
```

Question file format, one per line:

```json
{"question": "What torque for the flange bolts?", "relevant": [{"source": "manual.pdf", "page": 12}]}
```

Results are saved to `eval/results/`. I have not committed a question set and results yet, so this repo makes no accuracy claims.

## Repo layout

| Path | What it is |
|---|---|
| `backend/` | FastAPI app and the RAG pipeline |
| `ingestion/` | PDF to index pipeline |
| `frontend/` | React chat UI |
| `infra/main.bicep` | Key Vault, AI Search and Storage |
| `scripts/bootstrap-env.sh` | Finds resource names and writes a local `.env` |
| `scripts/eval_retrieval.py` | Retrieval evaluation |
| `scripts/dev/` | One-off scripts I used while debugging the index |
| `azure-pipelines.yml`, `.github/workflows/ci.yml` | CI for Azure DevOps and GitHub |

## Limitations

- Auth uses API keys from `.env`. A real deployment should use managed identity and Key Vault references.
- No user login on the API, and CORS is set for local development only.
- No conversation memory, each question is answered on its own.
- Chunking is fixed size by tokens, so tables and multi-page procedures can be split badly.
- The 2.4 gate value comes from the semantic ranker's documented scale and manual checks, not from a tuned eval yet.
