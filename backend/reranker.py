# backend/reranker.py
# Orders candidates by the semantic ranker score and decides if the best
# match is good enough to answer from.
#
# The Azure semantic ranker is a cross-encoder: it reads the question and
# each chunk together, so it judges relevance better than the first-stage
# hybrid score. Azure runs it over the top 50 hybrid results and returns
# @search.rerankerScore on a 0 to 4 scale.
#
# If the semantic ranker is off, rerank_score is None and we keep the
# hybrid (RRF) order. In that case there is no calibrated score to gate
# on, so the gate lets everything through and the prompt rules are the
# only protection against weak context.

from typing import Any

RERANK_SCORE_MAX = 4.0


def rerank(hits: list[dict[str, Any]], top_n: int) -> list[dict[str, Any]]:
    """Return the best top_n hits, highest rerank score first."""
    if not any(h.get("rerank_score") is not None for h in hits):
        return hits[:top_n]

    # sorted() is stable, so ties keep their hybrid order
    ranked = sorted(hits, key=lambda h: h.get("rerank_score") or 0.0, reverse=True)
    return ranked[:top_n]


def normalise(score: float) -> float:
    """Map a 0 to 4 rerank score onto 0 to 1."""
    return max(0.0, min(score / RERANK_SCORE_MAX, 1.0))


def passes_confidence_gate(hits: list[dict[str, Any]], min_score: float) -> bool:
    """True if we have enough evidence to let the LLM answer.

    hits must already be reranked (best first).
    """
    if not hits:
        return False
    best = hits[0].get("rerank_score")
    if best is None:
        return True  # ranker off, see note at the top of this file
    return best >= min_score
