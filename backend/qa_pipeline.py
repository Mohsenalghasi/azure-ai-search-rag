# backend/qa_pipeline.py
# The full question answering flow:
#   1. retrieve  - hybrid search (BM25 + vector, fused with RRF)
#   2. rerank    - semantic ranker score, best first
#   3. gate      - refuse if the best chunk is below MIN_RERANK_SCORE
#   4. answer    - GPT answers only from the kept chunks, with citations
#
# Refusing on weak evidence matters more than answering every question.
# For safety procedures a confident wrong answer is worse than "not found".

import logging
from typing import Any

import backend.config as cfg
from backend import answerer, reranker, retriever

log = logging.getLogger(__name__)

REFUSAL_MESSAGE = (
    "I could not find a reliable answer to that in the documents. "
    "Try rephrasing, or check the source manual directly."
)


def answer_question(question: str) -> dict[str, Any]:
    candidates = retriever.retrieve_chunks(question, top_k=cfg.RETRIEVE_TOP_K)
    top_chunks = reranker.rerank(candidates, top_n=cfg.CONTEXT_TOP_N)

    best = top_chunks[0].get("rerank_score") if top_chunks else None
    if not reranker.passes_confidence_gate(top_chunks, cfg.MIN_RERANK_SCORE):
        log.info("Refused: best rerank score %s below %s", best, cfg.MIN_RERANK_SCORE)
        return {"answer": REFUSAL_MESSAGE, "refused": True, "sources": []}

    context = answerer.build_context(top_chunks)
    answer = answerer.call_llm(question, context)

    return {
        "answer": answer,
        "refused": False,
        "sources": [
            {
                "source": c.get("source", ""),
                "page": c.get("page"),
                "score": c.get("rerank_score", c.get("score")),
                "text_preview": (c.get("content") or "")[:200],
            }
            for c in top_chunks
        ],
    }


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]) or "How do I isolate the main valve before maintenance?"
    out = answer_question(q)
    print(out["answer"])
    for s in out["sources"]:
        print("-", s["source"], "p", s["page"], "score", s["score"])
