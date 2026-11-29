import { useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, Play, X } from "lucide-react";
import { api, waitForRun } from "../api/client";
import type { Decision, RunResult, Sample } from "../api/types";
import { useApp } from "../lib/app-state";
import { QUEUE, decisionPill, money } from "../lib/format";
import { SCENARIO_TESTS, expectedLabel, fileParts, isEdge } from "../lib/scenarios";
import { ReplaySwitch } from "./ProcessPage";

type Outcome = { runId: string; decision: Decision; approved: number; queue: string | null; ok: boolean };

const actualLabel = (o: Outcome) =>
  o.decision === "APPROVED" ? `APPROVED ${money(o.approved)}`
    : o.decision === "PARTIALLY_APPROVED" ? `PARTIAL ${money(o.approved, 0)}`
    : o.decision === "REJECTED" ? "REJECTED"
    : `HOLD · ${o.queue ? QUEUE[o.queue as keyof typeof QUEUE]?.label ?? o.queue : "—"}`;

function judge(s: Sample, r: RunResult, runId: string): Outcome {
  const d = r.decision, e = s.expected;
  const ok = !!e && e.decision === d.decision && (e.approved_amount == null || Math.abs(e.approved_amount - d.approved_amount) < 0.01)
    && (e.owner_queue ?? null) === (d.owner_queue ?? null);
  return { runId, decision: d.decision, approved: d.approved_amount, queue: d.owner_queue, ok };
}

export function ScenariosPage() {
  const { samples, replay, bump, config } = useApp();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<"all" | "edge" | "clean" | "scan">("all");
  const [results, setResults] = useState<Record<string, Outcome>>({});
  const [running, setRunning] = useState<string | null>(null);
  const [batch, setBatch] = useState<{ done: number; ms: number; active: boolean } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const stop = useRef(false);

  const counts = useMemo(() => ({
    all: samples.length, edge: samples.filter(isEdge).length, clean: samples.filter((s) => !isEdge(s)).length, scan: samples.filter((s) => s.scanned).length,
  }), [samples]);
  const list = samples.filter((s) => filter === "all" || (filter === "scan" ? s.scanned : filter === "edge" ? isEdge(s) : !isEdge(s)));

  const runOne = async (s: Sample) => {
    const start = await api.runSample(s.file, replay ? "replay" : null);
    const r = await waitForRun(start.run_id);
    const o = judge(s, r, start.run_id);
    setResults((x) => ({ ...x, [s.file]: o }));
    return o;
  };

  const runAll = async () => {
    setConfirm(false);
    stop.current = false;
    await api.reset();                         // expected outcomes assume the starting history
    setResults({});
    const t0 = performance.now();
    setBatch({ done: 0, ms: 0, active: true });
    for (let i = 0; i < samples.length && !stop.current; i++) {
      setRunning(samples[i].file);
      try { await runOne(samples[i]); } catch { /* shown as not run */ }
      setBatch({ done: i + 1, ms: performance.now() - t0, active: i + 1 < samples.length });
    }
    setRunning(null);
    setBatch((b) => (b ? { ...b, active: false } : b));
    bump();
  };

  const openOne = async (s: Sample) => {
    const start = await api.runSample(s.file, replay ? "replay" : null);
    navigate(`/runs/${start.run_id}`);
  };

  const matched = Object.values(results).filter((o) => o.ok).length;
  const ran = Object.keys(results).length;

  return (
    <main className="page">
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 20, justifyContent: "space-between" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 720 }}>
          <span className="eyebrow">Scenario library</span>
          <h1 className="h1">{samples.length} test invoices</h1>
          <p className="lead">{counts.edge} edge cases and {counts.clean} clean invoices. Each expected decision was written by a person before the system existed.</p>
        </div>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 10 }}>
          {!confirm ? (
            <button type="button" className="btn btn-dark" style={{ height: 40, padding: "0 20px" }} disabled={!!batch?.active || !samples.length} onClick={() => setConfirm(true)}>
              <Play size={14} fill="currentColor" />Run all {samples.length}
            </button>
          ) : (
            <div className="card" style={{ padding: "10px 12px", display: "flex", alignItems: "center", gap: 10, fontSize: 13 }}>
              <span>This resets the demo history first, so results match the written expectations.</span>
              <button type="button" className="btn btn-dark" style={{ height: 32 }} onClick={runAll}>Reset and run</button>
              <button type="button" className="btn btn-light" style={{ height: 32 }} onClick={() => setConfirm(false)}>Cancel</button>
            </div>
          )}
        </div>
      </div>

      {(batch || ran > 0) && (
        <section aria-label="Run all progress" className="card" style={{ padding: "14px 16px", display: "flex", flexWrap: "wrap", alignItems: "center", gap: 16 }}>
          <div style={{ display: "flex", gap: 3, flex: "1 1 420px", minWidth: 0 }}>
            {samples.map((s) => {
              const o = results[s.file];
              const bg = o ? (o.ok ? "#1F8A5B" : "#C2410C") : running === s.file ? "#111111" : "#EDEDEA";
              return <span key={s.file} title={`${s.scenario}${o ? (o.ok ? " ✓" : " ✗") : ""}`} style={{ flex: 1, height: 22, borderRadius: 4, background: bg, animation: running === s.file ? "blink .8s infinite" : undefined }} />;
            })}
          </div>
          <span aria-live="polite" style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 15, fontWeight: 500 }}>
            {!batch?.active && ran === samples.length && matched === ran && <Check size={16} strokeWidth={2.2} color="#177A4F" />}
            <span className="num">{batch?.active ? `${batch.done} / ${samples.length} run` : `${matched} / ${ran} match`}</span>
          </span>
          <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
            {batch?.active ? "running in order, starting from a fresh history" : batch ? `finished in ${(batch.ms / 1000).toFixed(1)} s · rules ${config?.rules_version ?? ""}${replay ? " · replay" : ""}` : ""}
          </span>
          {batch?.active && <button type="button" className="btn btn-light" style={{ height: 30 }} onClick={() => { stop.current = true; }}>Stop</button>}
        </section>
      )}

      <div style={{ display: "flex", gap: 16, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }} role="group" aria-label="Filter scenarios">
          {([["all", `All ${counts.all}`], ["edge", `Edge cases · ${counts.edge}`], ["clean", `Clean · ${counts.clean}`], ["scan", `Scans · ${counts.scan}`]] as const).map(([id, label]) => (
            <button key={id} type="button" className="filter-btn" aria-pressed={filter === id} onClick={() => setFilter(id)}>{label}</button>
          ))}
        </div>
        <ReplaySwitch />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill,minmax(260px,1fr))", gap: 14 }}>
        {list.map((s) => {
          const o = results[s.file];
          const p = fileParts(s.file);
          return (
            <article key={s.file} className="card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span className="mono" style={{ fontSize: 13, fontWeight: 500 }}>{s.scenario}</span>
                <span className="mono" style={{ fontSize: 10.5, letterSpacing: ".05em", color: "var(--muted-2)", border: "1px solid #E2E2E2", borderRadius: 6, padding: "0 6px", lineHeight: "18px" }}>{s.scanned ? "SCAN" : "TYPED"}</span>
                <span style={{ flex: 1 }} />
                {o ? <Link to={`/runs/${o.runId}`} className="link-quiet">Open run</Link>
                  : <button type="button" onClick={() => openOne(s)} disabled={!!batch?.active} className="btn btn-light" style={{ height: 28, padding: "0 12px", fontSize: 12.5 }}><Play size={11} fill="currentColor" />Run</button>}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                <span style={{ fontSize: 14.5, fontWeight: 500, letterSpacing: "-0.01em", textTransform: "capitalize" }}>{p.vendor.replace(/-/g, " ")}</span>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p.invoice}</span>
              </div>
              <p style={{ margin: 0, fontSize: 13, color: "var(--muted-2)", lineHeight: 1.45, minHeight: 38 }}>{SCENARIO_TESTS[s.scenario ?? ""] ?? s.title}</p>
              <div style={{ borderTop: "1px solid var(--line-2)", paddingTop: 10, display: "flex", flexDirection: "column", gap: 7 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                  <span className="eyebrow" style={{ width: 62 }}>Expected</span>
                  {s.expected && <span className="pill" style={decisionPill(s.expected.decision)}>{expectedLabel(s)}</span>}
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, flexWrap: "wrap" }}>
                  <span className="eyebrow" style={{ width: 62 }}>Actual</span>
                  {o ? (
                    <>
                      <span className="pill" style={decisionPill(o.decision)}>{actualLabel(o)}</span>
                      {o.ok ? <span style={{ display: "inline-flex", alignItems: "center", gap: 3, color: "#177A4F" }}><Check size={12} strokeWidth={2.4} />matches</span>
                        : <span style={{ display: "inline-flex", alignItems: "center", gap: 3, color: "#B23A0A" }}><X size={12} strokeWidth={2.4} />differs</span>}
                    </>
                  ) : <span style={{ color: "var(--muted)" }}>{running === s.file ? "running…" : "not run yet"}</span>}
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </main>
  );
}
