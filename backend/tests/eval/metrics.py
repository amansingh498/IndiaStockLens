from typing import Any


def compute_tool_success_rate(tool_calls: list[dict[str, Any]]) -> float:
    """Return fraction of executed tool calls with status == 'ok'."""
    if not tool_calls:
        return 1.0
    succeeded = sum(1 for call in tool_calls if call.get("status") == "ok")
    return round(succeeded / len(tool_calls), 4)


def compute_retrieval_mrr(results: list[dict[str, Any]], expected_terms: list[str]) -> float:
    """Compute Mean Reciprocal Rank (single-query RR) for retrieved RAG chunks."""
    if not results or not expected_terms:
        return 0.0
    lowered_terms = [t.lower() for t in expected_terms]
    for rank, item in enumerate(results, start=1):
        content = str(item.get("content", "")).lower()
        if any(term in content for term in lowered_terms):
            return round(1.0 / rank, 4)
    return 0.0


def compute_citation_accuracy(answer: str, citations: list[str]) -> float:
    """Measure what fraction of expected citation sources are referenced in the answer."""
    if not citations:
        return 1.0 if "[Tool:" in answer or "[Source:" in answer else 0.0
    matched = 0
    for cit in citations:
        token = cit.split("(")[0].replace("Tool:", "").strip()
        if token and token in answer:
            matched += 1
    return round(matched / len(citations), 4)


def estimate_query_cost_usd(input_chars: int, output_chars: int) -> float:
    """Estimate Gemini Flash token cost (approx. 4 chars/token) for a research query."""
    input_tokens = input_chars / 4.0
    output_tokens = output_chars / 4.0
    # Approximate Flash pricing: $0.10 / 1M input, $0.40 / 1M output
    cost = (input_tokens * 0.10 + output_tokens * 0.40) / 1_000_000
    return round(cost, 6)
