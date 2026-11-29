import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, Check, Download, X } from "lucide-react";
import { useRun } from "../api/useRun";
import type { RunResult, Sample } from "../api/types";
import { useScenarioOf } from "../lib/app-state";
import { DECISION, dateTime, money, sourceLabel } from "../lib/format";
import { SCENARIO_TESTS } from "../lib/scenarios";
import { StageTimeline } from "../components/run/StageTimeline";
import { DecisionCard, DecisionSkeleton } from "../components/run/DecisionCard";
import { FindingsList } from "../components/run/Findings";
import { ValuesTable } from "../components/run/ValuesTable";
import { AuditPanel, downloadJson } from "../components/run/AuditPanel";
import { DocumentViewer } from "../components/run/DocumentViewer";

type Tab = "findings" | "values" | "audit";

function matchesExpected(s: Sample | null, r: RunResult | null): boolean | null {
  if (!s?.expected || !r) return null;
  const e = s.expected, d = r.decision;
  const near = (a: number | null, b: number | null) => a == null || b == null || Math.abs(a - b) < 0.01;
  return e.decision === d.decision && near(e.approved_amount, d.approved_amount) && (e.owner_queue ?? null) === (d.owner_queue ?? null);
}

function SourceBadge({ source }: { source?: string | null }) {
  const live = source?.startsWith("gemini") || source?.startsWith("groq");
  return (
    <span className="mono" title="Where the AI answer came from" style={{ fontSize: 11.5, color: live ? "#145F3E" : "#525252", background: live ? "#E8F5EE" : "#F1F1EF", borderRadius: 999, padding: "0 9px", lineHeight: "24px" }}>
      {live ? `live · ${source}` : sourceLabel(source)}
    </span>
  );
}

export function RunPage() {
  const { runId } = useParams();
  const run = useRun(runId);
  const scenarioOf = useScenarioOf();
  const [tab, setTab] = useState<Tab>("findings");
  const [lit, setLit] = useState<string[]>([]);
  const onHover = useCallback((k: string[]) => setLit(k), []);
  useEffect(() => { setTab("findings"); setLit([]); }, [runId]);

  const result = run.result;
  const sample = scenarioOf(run.filename);
  const code = sample?.scenario;
  const match = matchesExpected(sample, result);
  const nFindings = result ? result.stages.reduce((n, s) => n + s.findings.length, 0) : 0;
  const nValues = result?.invoice ? Object.values(result.invoice.fields).filter((f) => f.value != null).length : 0;
  const source = result?.extraction_meta?.source ?? run.stages.find((s) => s.key === "S3")?.summary?.source;

  const onPick = (key: string) => {
    setTab("values");
    setLit([key]);
  };

  if (!runId) return null;

  return (
    <div>
      <div style={{ padding: "22px 24px 0", display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 16 }}>
        <div style={{ flex: "1 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="eyebrow">Run {runId} · {dateTime(run.startedAt)}{code ? ` · ${code}` : ""}</span>
          <h1 style={{ margin: 0, fontSize: 32, fontWeight: 500, letterSpacing: "-0.03em", lineHeight: 1.1, overflowWrap: "anywhere" }}>{run.filename ?? "Loading run…"}</h1>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, fontSize: 13.5, color: "var(--muted)" }}>
            {code && SCENARIO_TESTS[code] && <span>{SCENARIO_TESTS[code]}.</span>}
            {match === true && (
              <span className="mono" style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "#177A4F", background: "#E8F5EE", borderRadius: 999, padding: "0 8px", lineHeight: "22px" }}>
                <Check size={13} strokeWidth={2} />matches expected · {DECISION[sample!.expected!.decision].short}
              </span>
            )}
            {match === false && (
              <span className="mono" title={`expected ${sample?.expected?.decision} ${money(sample?.expected?.approved_amount)}`} style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "#B23A0A", background: "#FDECE4", borderRadius: 999, padding: "0 8px", lineHeight: "22px" }}>
                <X size={13} strokeWidth={2} />differs from expected ({DECISION[sample!.expected!.decision].short}) · history may have changed it
              </span>
            )}
            {!run.done && <span className="mono" style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "#3A3A3A", background: "#F1F1EF", borderRadius: 999, padding: "0 8px", lineHeight: "22px" }}><span aria-hidden="true" style={{ width: 7, height: 7, borderRadius: "50%", background: "#4F46E5", animation: "blink 1s infinite" }} />running</span>}
          </div>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          {source && <SourceBadge source={source} />}
          {result && <button type="button" className="btn btn-light" onClick={() => downloadJson(result)}><Download size={15} strokeWidth={1.5} />Download JSON</button>}
          <Link to="/" className="btn btn-dark">New run</Link>
        </div>
      </div>

      {run.error && (
        <div role="alert" style={{ margin: "16px 24px 0", display: "flex", gap: 10, alignItems: "center", padding: "12px 16px", borderRadius: 12, background: "#FDECE4", color: "#8A2D08", fontSize: 13.5 }}>
          <AlertTriangle size={16} />{run.error}
        </div>
      )}

      <div className="run-grid">
        <StageTimeline stages={run.stages} live={run.live} />

        <div className="col-center">
          {result ? <DecisionCard result={result} animate={run.live} /> : <DecisionSkeleton />}
          <div role="tablist" aria-label="Run detail" className="tabs">
            {([["findings", "Findings", nFindings], ["values", "Extracted values", nValues], ["audit", "Audit", null]] as [Tab, string, number | null][]).map(([id, label, count]) => (
              <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)} disabled={!result}>
                {label}{count != null && result && <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{count}</span>}
              </button>
            ))}
          </div>
          {!result ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              {run.stages.flatMap((s) => s.findings.map((f, i) => (
                <div key={`${s.key}-${i}`} className="card slide-in" style={{ padding: "14px 16px", display: "flex", gap: 8, alignItems: "baseline", fontSize: 13.5 }}>
                  <span className="sev" style={{ color: "#525252", background: "#F1F1EF" }}>{f.rule}</span><span>{f.message}</span>
                </div>
              )))}
              <div className="card" style={{ padding: "28px 20px", background: "var(--panel)", color: "var(--muted)", fontSize: 13.5, textAlign: "center" }}>
                Findings appear here as each stage finishes. The decision is made only after all checks have run.
              </div>
            </div>
          ) : tab === "findings" ? (
            <FindingsList result={result} onHover={onHover} animate={run.live} />
          ) : tab === "values" ? (
            <ValuesTable result={result} lit={lit} onHover={onHover} />
          ) : (
            <AuditPanel result={result} />
          )}
        </div>

        <DocumentViewer runId={runId} result={result} lit={lit} onHover={onHover} onPick={onPick} />
      </div>
    </div>
  );
}
