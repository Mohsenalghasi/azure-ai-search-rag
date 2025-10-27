# backend/manual_retrieval_test.py

from backend.retriever import retrieve_chunks

def pretty_print_results(query, results, k=3):
    print("=" * 80)
    print(f"QUERY: {query}")
    print("=" * 80)
    print()

    for i, chunk in enumerate(results[:k], start=1):
        text = chunk.get("content", "")
        source = chunk.get("source", "UNKNOWN_SOURCE")
        page = chunk.get("page", "N/A")
        score = chunk.get("score", "N/A")

        print(f"[{i}] source: {source} (page {page})")
        print(f"    score: {score}")
        print("    text:")
        print("    " + text.replace("\n", "\n    ")[:800])
        print()

if __name__ == "__main__":
    test_queries = [
    "What is the goal of the anticipatory action drought trigger in Burkina Faso, and what ethical concerns were raised about how regions were selected?",
    "What risks or potential negative effects did reviewers warn about when activating early humanitarian interventions in Burkina Faso?",
    "Why did India refuse to grant visas to the US Commission on International Religious Freedom, and what concerns had the commission raised about India?",
]


    for q in test_queries:
        try:
            hits = retrieve_chunks(q, top_k=5)
            pretty_print_results(q, hits, k=3)
        except Exception as e:
            print("=" * 80)
            print(f"QUERY: {q}")
            print("ERROR during retrieval:")
            print(e)
            print("=" * 80)
            print()
