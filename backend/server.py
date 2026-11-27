# backend/server.py
# FastAPI app. Run with: uvicorn backend.server:app --reload

import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.qa_pipeline import answer_question

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
log = logging.getLogger("server")

app = FastAPI(
    title="Engineering Docs RAG API",
    description="Answers questions from engineering PDFs with citations",
    version="0.2.0",
)

# Frontend dev server. Set FRONTEND_URL if it runs somewhere else.
allowed_origins = [os.getenv("FRONTEND_URL", "http://localhost:5173"), "http://127.0.0.1:5173"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type"],
)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class SourceItem(BaseModel):
    source: str
    page: int | None = None
    score: float | None = None
    text_preview: str | None = None


class AskResponse(BaseModel):
    answer: str
    refused: bool
    sources: list[SourceItem]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/ask", response_model=AskResponse)
def ask(req: AskRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question is empty")

    try:
        result = answer_question(question)
    except RuntimeError as exc:
        # Azure call failed. Log the detail, don't send it to the browser.
        log.error("Pipeline failed: %s", exc)
        raise HTTPException(status_code=502, detail="Upstream search or model call failed")

    return AskResponse(
        answer=result["answer"],
        refused=result["refused"],
        sources=[SourceItem(**s) for s in result["sources"][:3]],
    )
