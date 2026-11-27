from backend.reranker import normalise, passes_confidence_gate, rerank


def _hit(name, rerank_score):
    return {"chunk_id": name, "rerank_score": rerank_score}


def test_rerank_sorts_by_rerank_score():
    hits = [_hit("a", 1.0), _hit("b", 3.5), _hit("c", 2.0)]
    assert [h["chunk_id"] for h in rerank(hits, 2)] == ["b", "c"]


def test_rerank_keeps_hybrid_order_when_ranker_off():
    hits = [_hit("a", None), _hit("b", None), _hit("c", None)]
    assert [h["chunk_id"] for h in rerank(hits, 2)] == ["a", "b"]


def test_gate_passes_at_threshold():
    assert passes_confidence_gate([_hit("a", 2.4)], 2.4)


def test_gate_blocks_below_threshold():
    assert not passes_confidence_gate([_hit("a", 2.39)], 2.4)


def test_gate_blocks_when_nothing_found():
    assert not passes_confidence_gate([], 2.4)


def test_gate_lets_through_when_ranker_off():
    assert passes_confidence_gate([_hit("a", None)], 2.4)


def test_normalise():
    assert normalise(2.4) == 0.6
    assert normalise(9) == 1.0
