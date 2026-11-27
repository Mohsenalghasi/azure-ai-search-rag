from fastapi.testclient import TestClient

from backend import qa_pipeline
from backend.server import app


def _fake_hits(score):
    return [{"content": "Close valve V-12 before work.", "source": "sop.pdf",
             "page": 4, "chunk_id": "c1", "score": 0.03, "rerank_score": score}]


def test_answers_when_evidence_is_strong(monkeypatch):
    monkeypatch.setattr(qa_pipeline.retriever, "retrieve_chunks", lambda q, top_k: _fake_hits(3.2))
    monkeypatch.setattr(qa_pipeline.answerer, "call_llm", lambda q, ctx: "Close V-12 [sop.pdf p4]")

    out = qa_pipeline.answer_question("How do I isolate the pump?")
    assert out["refused"] is False
    assert out["answer"] == "Close V-12 [sop.pdf p4]"
    assert out["sources"][0]["page"] == 4


def test_refuses_and_skips_llm_when_evidence_is_weak(monkeypatch):
    monkeypatch.setattr(qa_pipeline.retriever, "retrieve_chunks", lambda q, top_k: _fake_hits(1.1))

    def llm_must_not_run(q, ctx):
        raise AssertionError("LLM should not be called below the gate")

    monkeypatch.setattr(qa_pipeline.answerer, "call_llm", llm_must_not_run)

    out = qa_pipeline.answer_question("What is the capital of France?")
    assert out["refused"] is True
    assert out["sources"] == []


def test_api_returns_502_when_azure_fails(monkeypatch):
    def boom(q):
        raise RuntimeError("Search request failed (503)")

    monkeypatch.setattr("backend.server.answer_question", boom)
    r = TestClient(app).post("/api/ask", json={"question": "anything"})
    assert r.status_code == 502
    assert "503" not in r.text


def test_api_rejects_empty_question():
    r = TestClient(app).post("/api/ask", json={"question": "   "})
    assert r.status_code == 422


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}
