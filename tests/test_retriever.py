import pytest

from backend.retriever import build_search_body, parse_hits

VEC = [0.1, 0.2, 0.3]


def test_hybrid_sends_text_and_vector():
    body = build_search_body("pump seal leak", VEC, 20, "hybrid", "")
    assert body["search"] == "pump seal leak"
    assert body["vectorQueries"][0]["vector"] == VEC
    assert body["vectorQueries"][0]["k"] == 20
    assert "queryType" not in body


def test_hybrid_with_semantic_config_turns_on_ranker():
    body = build_search_body("pump seal leak", VEC, 20, "hybrid", "default")
    assert body["queryType"] == "semantic"
    assert body["semanticConfiguration"] == "default"


def test_vector_only_has_no_text_and_no_ranker():
    body = build_search_body("pump seal leak", VEC, 10, "vector", "default")
    assert "search" not in body
    assert "queryType" not in body


def test_keyword_only_has_no_vector():
    body = build_search_body("P-101A", None, 10, "keyword", "")
    assert body["search"] == "P-101A"
    assert "vectorQueries" not in body


def test_vector_mode_without_vector_fails():
    with pytest.raises(ValueError):
        build_search_body("q", None, 10, "vector", "")


def test_parse_hits_reads_scores():
    data = {"value": [{
        "content": "Close valve V-12.", "source": "sop.pdf", "page": 4,
        "chunk_id": "c1", "@search.score": 0.03, "@search.rerankerScore": 3.1,
    }]}
    hit = parse_hits(data)[0]
    assert hit["source"] == "sop.pdf"
    assert hit["score"] == 0.03
    assert hit["rerank_score"] == 3.1


def test_parse_hits_without_ranker_gives_none():
    hit = parse_hits({"value": [{"content": "x", "@search.score": 1.2}]})[0]
    assert hit["rerank_score"] is None


def test_eval_counts_first_relevant_rank():
    from scripts.eval_retrieval import first_hit_rank

    hits = [{"source": "a.pdf", "page": 1}, {"source": "b.pdf", "page": 7}]
    assert first_hit_rank(hits, [{"source": "b.pdf", "page": 7}]) == 2
    assert first_hit_rank(hits, [{"source": "c.pdf", "page": 1}]) is None
