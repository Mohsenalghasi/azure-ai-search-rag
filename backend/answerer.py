import requests
from typing import List, Dict
import backend.config as cfg
import backend.retriever as retriever


def _build_context(chunks: List[Dict], max_chars: int = 8000) -> str:
    """
    Build the augmented context for the LLM:
    - Take the top retrieved chunks from retriever
    - Attach source and page to each chunk like [file.pdf p12]
    - Join them all into one big block
    - Limit size so we don't send too many tokens (cost control)
    """
    parts = []
    total_len = 0

    for hit in chunks:
        src = hit.get("source", "unknown.pdf")
        page = hit.get("page", "?")
        text = (hit.get("content", "") or "").strip()

        if not text:
            continue

        block = f"[{src} p{page}]\n{text}\n"
        this_len = len(block)

        if total_len + this_len > max_chars:
            break

        parts.append(block)
        total_len += this_len

    if not parts:
        return "NO_MATCHES_FOUND"

    return "\n\n-----\n\n".join(parts)


def _call_llm(question: str, context: str) -> str:
    """
    Call your Azure OpenAI chat deployment (gpt-4o-mini) to generate the final answer.

    Rules we give the model:
    - ONLY answer from the provided context
    - If answer is not in context, say you don't know
    - Include citations [filename.pdf p7] when you are using info
    - Keep it clear and safe (no guessing unsafe steps)
    """

    url = (
        f"{cfg.AZURE_OPENAI_ENDPOINT}"
        f"/openai/deployments/{cfg.AZURE_OPENAI_DEPLOYMENT_CHAT}/chat/completions"
        f"?api-version={cfg.AZURE_OPENAI_API_VERSION}"
    )

    headers = {
        "Content-Type": "application/json",
        "api-key": cfg.AZURE_OPENAI_API_KEY,
    }

    system_instruction = (
        "You answer questions about maintenance / safety procedures using ONLY the provided context.\n"
        "Rules:\n"
        "1. If the context does not contain the answer, reply: 'I cannot find that in the documents.'\n"
        "2. When you state a fact that comes from the context, add the citation like [filename.pdf p12].\n"
        "3. Do NOT invent steps. Do NOT guess. Do NOT make up safety advice.\n"
        "4. Be clear and step-by-step if it's an instruction.\n"
        "5. If there are warnings in the text, include them."
    )

    user_prompt = (
        f"Question:\n{question}\n\n"
        f"Context from internal documents:\n{context}\n\n"
        "Now answer the question using ONLY the context above."
    )

    body = {
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user",   "content": user_prompt}
        ],
        "temperature": 0.2,   # low = less hallucination, cheaper to review
        "max_tokens": 500
    }

    r = requests.post(url, headers=headers, json=body, timeout=30)
    if not r.ok:
        raise RuntimeError(
            f"LLM request failed ({r.status_code}): {r.text[:500]}"
        )

    data = r.json()
    return data["choices"][0]["message"]["content"].strip()


def answer_question(question: str, top_k: int = 5) -> dict:
    """
    This is the full RAG pipeline:
    R = retrieve relevant chunks from your search index
    A = build context block from those chunks
    G = generate final answer using LLM

    We return both:
    - final answer text (with inline citations)
    - source list (for your frontend to show 'Sources')
    """
    # R
    chunks = retriever.retrieve_chunks(question, top_k=top_k)

    # A
    context_block = _build_context(chunks)

    # G
    final_answer = _call_llm(question, context_block)

    # Return answer + debug info
    return {
        "answer": final_answer,
        "sources": [
            {
                "source": c.get("source", ""),
                "page": c.get("page", None),
                "score": c.get("score", 0.0)
            }
            for c in chunks
        ]
    }


# manual test helper (run: python backend/answerer.py)
if __name__ == "__main__":
    q = "How do I isolate the main valve before maintenance?"
    out = answer_question(q, top_k=5)
    print("ANSWER:\n")
    print(out["answer"])
    print("\nSOURCES:\n")
    for s in out["sources"]:
        print("-", s)
