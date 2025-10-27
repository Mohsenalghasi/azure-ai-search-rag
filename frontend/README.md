# 🧠 Engineering Insight RAG Assistant

An end-to-end **Retrieval-Augmented Generation (RAG)** application that answers **engineering, safety, and operational** questions using indexed PDF documents stored in **Azure Cognitive Search** and processed through **Azure OpenAI (GPT-4o-mini)**.

This assistant helps engineers and safety officers quickly access standard operating procedures (SOPs), maintenance steps, and compliance rules securely, without relying on public LLM data.

---

## ⚙️ Project Overview

| Component | Description |
|------------|--------------|
| **Backend** | FastAPI server that retrieves document chunks from Azure Cognitive Search and generates verified answers using Azure OpenAI. |
| **Frontend** | React + Vite + Tailwind app providing a clean chat interface for asking questions and viewing source context. |
| **Indexing Pipeline** | Python scripts that process PDF files, create embeddings, and upload them to the Azure Cognitive Search vector index. |

---

## 🏗️ Folder Structure

engineering-insight-rag-assistant/
│
├── backend/ # FastAPI backend
│ ├── server.py # Main API entrypoint
│ ├── retriever.py # Retrieves relevant chunks from Azure Cognitive Search
│ ├── answerer.py # Calls Azure OpenAI for final answer generation
│ ├── config.py # Loads Azure credentials and constants
│ └── init.py
│
├── frontend/ # React web client
│ ├── src/
│ ├── vite.config.js
│ └── tailwind.config.js
│
├── ingestion/ # PDF embedding and upload pipeline
│ ├── ingestion.py
│ ├── diag_index_v2.py
│ └── README.md
│
├── pipelines/ # Optional data preparation scripts
│
├── .gitignore
├── requirements.txt
├── README.md # ← you are reading this file
└── .env # (ignored) contains API keys for local dev

yaml
Copy code

---

## 🔑 Environment Variables

Create a `.env` file in the project root with the following keys (never commit it to GitHub):

Azure Cognitive Search
AZURE_SEARCH_ENDPOINT=https://<your-search-service>.search.windows.net
AZURE_SEARCH_API_KEY=<your-search-key>
AZURE_SEARCH_INDEX=docs-index

Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://<your-openai-resource>.openai.azure.com
AZURE_OPENAI_API_KEY=<your-openai-key>
AZURE_OPENAI_DEPLOYMENT_EMBED=text-embedding-3-large
AZURE_OPENAI_DEPLOYMENT_CHAT=chat-4o-mini
AZURE_OPENAI_API_VERSION=2024-06-01

yaml
Copy code

---

## 🚀 Run Locally

### 1. Create and activate virtual environment
```bash
python -m venv .venv
.venv\Scripts\activate
2. Install dependencies
bash
Copy code
pip install -r requirements.txt
3. Run backend (FastAPI)
bash
Copy code
uvicorn backend.server:app --host 127.0.0.1 --port 8000 --reload
4. Run frontend (Vite + React)
bash
Copy code
cd frontend
npm install
npm run dev
Frontend runs typically on http://localhost:5173
Backend runs on http://127.0.0.1:8000

👤 Author & Environment
Author: Mohsen

Environment: Azure Cognitive Services + Python (FastAPI) + React (Vite)

Purpose: Secure enterprise knowledge assistant for engineering operations

Status: Development phase (RAG pipeline complete, LLM integrated)

🧩 Key Features
Retrieval-Augmented Generation (RAG) pipeline

Secure PDF ingestion and vector embedding

Azure Cognitive Search as a vector DB

GPT-4o-mini for controlled, source-bound answers

Clear source citations [filename.pdf p#] in responses

Modular and cloud-deployable architecture

yaml
Copy code

---

✅ **Now this is perfect for GitHub, Azure DevOps, or documentation.**  
Would you like me to now give you the `.gitignore` (specifically tuned for Python + Node + Azure + .env)?
