import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import { api } from "../api/client";
import type { QueueName } from "../api/types";
import { useFetch } from "../lib/app-state";
import { DECISION, QUEUE, QUEUE_ORDER, ago, decisionPill, money } from "../lib/format";

export function QueuesPage() {
  const { data, loading } = useFetch(() => api.queues(), []);
  const [q, setQ] = useState<QueueName>("FRAUD_REVIEW");
  const total = data ? Object.values(data).reduce((n, l) => n + (l?.length ?? 0), 0) : 0;

  // Open the first non-empty queue.
  useEffect(() => {
    if (data && !(data[q]?.length)) {
      const first = QUEUE_ORDER.find((x) => data[x]?.length);
      if (first) setQ(first);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const items = data?.[q] ?? [];
  return (
    <main className="page">
      <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 760 }}>
        <span className="eyebrow">Work queues</span>
        <h1 className="h1">{loading && !data ? "Loading…" : total === 0 ? "Nothing needs a person" : `${total} invoice${total > 1 ? "s" : ""} need${total === 1 ? "s" : ""} a person`}</h1>
        <p className="lead">Each hold names one owning team and one next action. Queues are in priority order.</p>
      </div>
      <div role="tablist" aria-label="Queues" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {QUEUE_ORDER.map((id) => {
          const on = id === q, n = data?.[id]?.length ?? 0, c = QUEUE[id];
          return (
            <button key={id} type="button" role="tab" aria-selected={on} onClick={() => setQ(id)}
              style={{ display: "inline-flex", alignItems: "center", gap: 8, border: `1px solid ${on ? "#111" : "#E2E2E2"}`, background: on ? "#111" : "#FFF", color: on ? "#FFF" : "#3A3A3A", fontSize: 13.5, borderRadius: 999, padding: "7px 14px", cursor: "pointer" }}>
              <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: "50%", background: c.color }} />{c.label}
              <span className="mono num" style={{ fontSize: 11.5, padding: "0 6px", borderRadius: 999, background: on ? "rgba(255,255,255,.18)" : "#F1F1EF", color: on ? "#FFF" : "#525252" }}>{n}</span>
            </button>
          );
        })}
      </div>
      {items.length ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {items.map((it) => (
            <article key={it.run_id} className="card" style={{ padding: "18px 20px", display: "flex", flexWrap: "wrap", gap: 18, alignItems: "flex-start" }}>
              <div style={{ flex: "1 1 520px", minWidth: 0, display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
                  <Link className="chip" to={`/runs/${it.run_id}`} style={{ fontSize: 12.5 }}>{it.invoice_no ?? it.filename}</Link>
                  <span style={{ fontSize: 14, color: "var(--muted-2)" }}>{it.vendor_name ?? it.vendor_id ?? "unknown vendor"}{!it.vendor_confirmed && it.vendor_name ? " (identity not confirmed)" : ""}</span>
                  <span className="pill" style={decisionPill(it.decision)}>{DECISION[it.decision].short}</span>
                  {it.scenario && <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{it.scenario}</span>}
                </div>
                <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                  <ArrowRight size={16} strokeWidth={2} style={{ flex: "0 0 16px", marginTop: 3 }} />
                  <span style={{ fontSize: 16, fontWeight: 500, letterSpacing: "-0.01em", lineHeight: 1.45 }}>{it.next_action}</span>
                </div>
                <p style={{ margin: 0, fontSize: 13.5, color: "var(--muted)", lineHeight: 1.5, paddingLeft: 26 }}>{it.headline}</p>
              </div>
              <div style={{ flex: "0 0 200px", display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 6, textAlign: "right" }}>
                <span className="num" style={{ fontSize: 22, fontWeight: 500, letterSpacing: "-0.02em" }}>{money(it.held)}</span>
                <span className="mono num" style={{ fontSize: 12, color: "var(--muted)" }}>held of {money(it.total)}</span>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{ago(it.at)}</span>
                <Link className="btn btn-light" to={`/runs/${it.run_id}`} style={{ height: 32, marginTop: 4 }}>Open run</Link>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="card" style={{ padding: "56px 24px", display: "flex", flexDirection: "column", alignItems: "center", gap: 10, textAlign: "center", background: "var(--panel)" }}>
          <CheckCircle2 size={28} strokeWidth={1.5} color="#1F8A5B" />
          <span style={{ fontSize: 18, fontWeight: 500, letterSpacing: "-0.02em" }}>Nothing waiting for {QUEUE[q].label}</span>
          <span style={{ fontSize: 13.5, color: "var(--muted)" }}>New holds for this team will appear here with their next action.</span>
        </div>
      )}
    </main>
  );
}
