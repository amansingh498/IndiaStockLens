import React, { useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  Loader2,
  Send,
  Sparkles,
} from "lucide-react";

const SAMPLE_QUERIES = [
  "Compare TCS and INFY valuation and margins",
  "Why did ONGC move recently?",
  "Analyse RELIANCE fundamentals and major risks",
];

function renderInline(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|\[(?:Tool|Source):[^\]]+\])/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("[Tool:") || part.startsWith("[Source:")) {
      return (
        <span key={idx} className="inline-cite">
          {part.slice(1, -1)}
        </span>
      );
    }
    return part;
  });
}

function FormattedReport({ markdown }) {
  const lines = String(markdown || "").split(/\r?\n/);
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i].trimEnd();
    if (!line.trim()) {
      i += 1;
      continue;
    }

    if (line.startsWith("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|/.test(lines[i + 1])) {
      const parseRow = (row) =>
        row
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((cell) => cell.trim());
      const headers = parseRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(parseRow(lines[i]));
        i += 1;
      }
      blocks.push(
        <div key={`tbl-${i}`} className="report-table-wrap">
          <table className="report-table">
            <thead>
              <tr>
                {headers.map((h, idx) => (
                  <th key={idx}>{renderInline(h)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {headers.map((_, cIdx) => (
                    <td key={cIdx}>{renderInline(row[cIdx] || "")}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    if (/^#{1,3}\s+/.test(line)) {
      const level = line.match(/^(#{1,3})/)[1].length;
      const text = line.replace(/^#{1,3}\s+/, "");
      const Tag = level === 1 ? "h2" : level === 2 ? "h3" : "h4";
      blocks.push(
        <Tag key={`h-${i}`} className={`report-h${level}`}>
          {renderInline(text)}
        </Tag>
      );
      i += 1;
      continue;
    }

    if (/^[-*]\s+/.test(line.trim())) {
      const items = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${i}`} className="report-list">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(line.trim())) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol key={`ol-${i}`} className="report-list ordered">
          {items.map((item, idx) => (
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    blocks.push(
      <p key={`p-${i}`} className="report-p">
        {renderInline(line)}
      </p>
    );
    i += 1;
  }

  return <div className="report-prose">{blocks}</div>;
}

export default function ResearchAgentPanel({ apiBase }) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [elapsedMs, setElapsedMs] = useState(null);
  const [showTrace, setShowTrace] = useState(false);
  const [copied, setCopied] = useState(false);

  async function runQuery(promptText) {
    const cleaned = (promptText ?? query).trim();
    if (cleaned.length < 3) return;
    setQuery(cleaned);
    setLoading(true);
    setError("");
    setCopied(false);
    const started = performance.now();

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
      setElapsedMs(Math.round(performance.now() - started));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run research query.");
    } finally {
      setLoading(false);
    }
  }

  function handleCopy() {
    if (!result?.answer) return;
    navigator.clipboard?.writeText(result.answer);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <section id="research" className="data-panel research-workbench">
      <div className="workbench-header">
        <div>
          <span className="workbench-eyebrow">Research Workbench</span>
          <h3>Equity Research Desk</h3>
        </div>
        <div className="workbench-samples" aria-label="Sample research queries">
          {SAMPLE_QUERIES.map((sample) => (
            <button
              key={sample}
              type="button"
              className="sample-pill"
              disabled={loading}
              onClick={() => runQuery(sample)}
            >
              {sample}
            </button>
          ))}
        </div>
      </div>

      <form className="workbench-input" onSubmit={(e) => { e.preventDefault(); runQuery(query); }}>
        <Sparkles size={16} className="workbench-input-icon" aria-hidden="true" />
        <input
          aria-label="Research question"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Ask for a company deep dive, peer comparison, price-move attribution, or filing lookup..."
        />
        <button disabled={loading || query.trim().length < 3} type="submit">
          {loading ? <Loader2 className="spin" size={16} /> : <Send size={16} />}
          {loading ? "Researching..." : "Run Research"}
        </button>
      </form>

      {error && (
        <div className="notice error">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <article className="report-card">
          <header className="report-toolbar">
            <div className="report-meta">
              {result.intent && (
                <span className="meta-tag">{result.intent.replace("_", " ")}</span>
              )}
              {typeof result.verification_passed === "boolean" && (
                <span className={`meta-tag ${result.verification_passed ? "verified" : "warn"}`}>
                  <CheckCircle2 size={13} />
                  {result.verification_passed ? "Evidence verified" : "Unverified"}
                </span>
              )}
              {elapsedMs !== null && (
                <span className="meta-tag tabular">{(elapsedMs / 1000).toFixed(1)}s</span>
              )}
            </div>
            <button type="button" className="copy-btn" onClick={handleCopy}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? "Copied" : "Copy Report"}
            </button>
          </header>

          <FormattedReport markdown={result.answer} />

          <footer className="evidence-drawer">
            <button
              type="button"
              className="evidence-toggle"
              onClick={() => setShowTrace((prev) => !prev)}
            >
              {showTrace ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
              <FileText size={14} />
              <span>
                Evidence & Provenance ({result.tool_calls?.length || 0} tools ·{" "}
                {result.citations?.length || 0} citations)
              </span>
            </button>

            {showTrace && (
              <div className="evidence-body">
                {Array.isArray(result.tool_calls) && result.tool_calls.length > 0 && (
                  <div className="evidence-group">
                    <h5>Executed Tools</h5>
                    <div className="tool-trace-list">
                      {result.tool_calls.map((call, idx) => (
                        <div key={`${call.name}-${idx}`} className="tool-trace-row">
                          <code>{call.name}</code>
                          <span className="tool-args">{JSON.stringify(call.arguments || {})}</span>
                          <span className={`tool-status ${call.status}`}>{call.status}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {Array.isArray(result.citations) && result.citations.length > 0 && (
                  <div className="evidence-group">
                    <h5>Citations</h5>
                    <ul className="research-citations">
                      {result.citations.map((cit) => (
                        <li key={cit}>{cit}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </footer>
        </article>
      )}
    </section>
  );
}
