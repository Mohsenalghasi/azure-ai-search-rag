# backend/server.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List

# import the real RAG pipeline
from backend.answerer import answer_question

# -----------------------------------------------------------------------------
# Create FastAPI app
# -----------------------------------------------------------------------------

app = FastAPI(
    title="Engineering Insight Assistant RAG API",
    description="Backend API for RAG assistant",
    version="0.1.0",
)

# Allow frontend (localhost:5173) to call backend (localhost:8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------------------------------------------------------
# Pydantic models for request/response
# -----------------------------------------------------------------------------

class AskRequest(BaseModel):
    question: str

class SourceItem(BaseModel):
    source: str
    page: int | None = None
    score: float | None = None
    text_preview: str | None = None

class AskResponse(BaseModel):
    answer: str
    sources: List[SourceItem]

# -----------------------------------------------------------------------------
# Route: /api/ask
# -----------------------------------------------------------------------------

@app.post("/api/ask", response_model=AskResponse)
def ask_question(req: AskRequest):
    """
    1. Run full RAG pipeline (retrieve → build context → LLM generate)
    2. Return final answer + sources back to frontend
    """

    question = req.question.strip()

    # Run the full pipeline from answerer.py
    rag_output = answer_question(question, top_k=5)

    final_answer = rag_output["answer"]
    srcs_in = rag_output["sources"]  # list of {source, page, score}

    # Build SourceItem list for response model
    srcs_out: List[SourceItem] = []
    for s in srcs_in[:3]:
        srcs_out.append(
            SourceItem(
                source=s.get("source", ""),
                page=s.get("page", None),
                score=s.get("score", None),
                text_preview=None  # optional: we could add snippet here if you want
            )
        )

    return AskResponse(
        answer=final_answer,
        sources=srcs_out
    )
