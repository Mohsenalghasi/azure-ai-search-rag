# backend/answerer.py
# Builds the prompt context from retrieved chunks and calls the chat model.
# The full flow (retrieve, rerank, gate, answer) lives in qa_pipeline.py.

import requests
from typing import List, Dict
import backend.config as cfg


def build_context(chunks: List[Dict], max_chars: int = 8000) -> str:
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


def call_llm(question: str, context: str) -> str:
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
