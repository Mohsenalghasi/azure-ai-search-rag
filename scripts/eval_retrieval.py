"""Compare retrieval set-ups on a labelled question set.

Usage:
    PYTHONPATH=. python scripts/eval_retrieval.py eval/questions.jsonl --k 5

Each line of the questions file:
    {"question": "...", "relevant": [{"source": "manual.pdf", "page": 12}]}

A hit counts if a returned chunk has the same source file and page as
one of the relevant entries. Results are printed and saved to
eval/results/ so the numbers can be committed next to the question set.
"""

import argparse
import json
import time
from pathlib import Path

import backend.config as cfg
from backend import reranker, retriever

SETUPS = {
    "vector": {"mode": "vector", "rerank": False},
    "hybrid": {"mode": "hybrid", "rerank": False},
    "hybrid+rerank": {"mode": "hybrid", "rerank": True},
}


def load_questions(path: Path) -> list[dict]:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not row.get("question") or not row.get("relevant"):
            raise ValueError(f"line {n}: needs 'question' and 'relevant'")
        rows.append(row)
    return rows


def first_hit_rank(hits: list[dict], relevant: list[dict]) -> int | None:
    wanted = {(r["source"], r.get("page")) for r in relevant}
    for rank, h in enumerate(hits, start=1):
        if (h.get("source"), h.get("page")) in wanted:
            return rank
    return None


def run_setup(questions: list[dict], mode: str, use_rerank: bool, k: int) -> dict:
    found, reciprocal_ranks = 0, []
    for q in questions:
        hits = retriever.retrieve_chunks(q["question"], top_k=cfg.RETRIEVE_TOP_K, mode=mode)
        hits = reranker.rerank(hits, k) if use_rerank else hits[:k]
        rank = first_hit_rank(hits, q["relevant"])
        found += rank is not None
        reciprocal_ranks.append(1 / rank if rank else 0.0)
    n = len(questions)
    return {f"recall@{k}": round(found / n, 3), f"mrr@{k}": round(sum(reciprocal_ranks) / n, 3)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("questions", type=Path)
    ap.add_argument("--k", type=int, default=5)
    args = ap.parse_args()

    if missing := cfg.missing_settings():
        raise SystemExit(f"Missing settings in .env: {', '.join(missing)}")

    questions = load_questions(args.questions)
    if not cfg.AZURE_SEARCH_SEMANTIC_CONFIG:
        print("Semantic config not set, 'hybrid+rerank' will equal 'hybrid'.")

    results = {}
    for name, setup in SETUPS.items():
        results[name] = run_setup(questions, setup["mode"], setup["rerank"], args.k)
        print(f"{name:15} {results[name]}")

    out_dir = Path("eval/results")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out_file.write_text(json.dumps({
        "questions_file": str(args.questions),
        "num_questions": len(questions),
        "k": args.k,
        "index": cfg.AZURE_SEARCH_INDEX,
        "results": results,
    }, indent=2))
    print(f"Saved to {out_file}")


if __name__ == "__main__":
    main()
