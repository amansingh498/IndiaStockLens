import React, { useState } from "react";
import { AlertCircle, Bot, CheckCircle2, Loader2, Send, Wrench } from "lucide-react";

const SAMPLE_QUERIES = [
  "Compare TCS and INFY valuation and growth",
  "Why did ONGC move recently?",
  "Analyze RELIANCE fundamentals and major risks",
];

export default function ResearchAgentPanel({ apiBase }) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function runQuery(promptText) {
    const cleaned = (promptText ?? query).trim();
    if (cleaned.length < 3) return;
    setQuery(cleaned);
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${apiBase}/research`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: cleaned, mode: "graph" }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Research endpoint returned ${response.status}`);
      }
      setResult(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run research query.");
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(event) {
    event.preventDefault();
    runQuery(query);
  }

  return (
    <section id="research" className="data-panel research-panel">
      <div className="panel-title">
        <Bot size={18} />
        <h3>AI Financial Research Agent</h3>
        <span>LangGraph</span>
      </div>

      <div className="quick-tickers research-samples" aria-label="Sample research queries">
        {SAMPLE_QUERIES.map((sample) => (
          <button
            key={sample}
            type="button"
            disabled={loading}
            onClick={() => runQuery(sample)}
          >
            {sample}
          </button>
        ))}
      </div>

      <form className="searchbar research-form" onSubmit={handleSubmit}>
        <Bot size={18} aria-hidden="true" />
        <input
          aria-label="Research question"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Ask about fundamentals, comparisons, recent price moves, or filings..."
        />
        <button disabled={loading || query.trim().length < 3} type="submit">
          {loading ? <Loader2 className="spin" size={18} /> : <Send size={18} />}
          Research
        </button>
      </form>

      {error && (
        <div className="notice error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="research-output">
          <div className="research-meta">
            {result.intent && <span className="research-badge">Intent: {result.intent}</span>}
            {typeof result.verification_passed === "boolean" && (
              <span className={`research-badge ${result.verification_passed ? "ok" : "warn"}`}>
                <CheckCircle2 size={14} />
                {result.verification_passed ? "Verified" : "Needs review"}
              </span>
            )}
            <span className="research-badge">{result.model}</span>
          </div>

          <div className="research-answer">{result.answer}</div>

          {Array.isArray(result.tool_calls) && result.tool_calls.length > 0 && (
            <div className="research-section">
              <h4>
                <Wrench size={14} /> Tool Execution Trace ({result.tool_calls.length})
              </h4>
              <div className="research-chips">
                {result.tool_calls.map((call, idx) => (
                  <span key={`${call.name}-${idx}`} className="research-chip">
                    {call.name} ({call.status})
                  </span>
                ))}
              </div>
            </div>
          )}

          {Array.isArray(result.citations) && result.citations.length > 0 && (
            <div className="research-section">
              <h4>Sources & Citations</h4>
              <ul className="research-citations">
                {result.citations.map((cit) => (
                  <li key={cit}>{cit}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
