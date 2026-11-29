import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BarChart3, Lock } from "lucide-react";
import { api } from "../api/client";
import type { Decision } from "../api/types";
import { useApp, useFetch } from "../lib/app-state";
import { DECISION, QUEUE, QUEUE_ORDER, decisionPill, money, moneyShort, sourceLabel, time } from "../lib/format";

const DEC_ORDER: Decision[] = ["APPROVED", "PARTIALLY_APPROVED", "ON_HOLD", "REJECTED"];
const DEC_COLOR: Record<Decision, string> = { APPROVED: "#1F8A5B", PARTIALLY_APPROVED: "#B7791F", ON_HOLD: "#4F46E5", REJECTED: "#C2410C" };

export function DashboardPage() {
  const { config } = useApp();
  const { data: d, loading } = useFetch(() => api.dashboard(), []);
  const ref = useFetch(() => api.reference(), []);
  const [hover, setHover] = useState<Decision | null>(null);
  const navigate = useNavigate();
  const vendorName = (id: string) => ref.data?.vendors.find((v) => v.vendor_id === id)?.legal_name ?? id;

  if (loading && !d) return <main className="page"><span className="skeleton" style={{ height: 40, width: 420 }} /></main>;
  if (!d || d.runs === 0) {
    return (
      <main className="page">
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}><span className="eyebrow">Dashboard</span><h1 className="h1">No runs yet</h1></div>
        <div className="card" style={{ padding: "64px 24px", display: "flex", flexDirection: "column", alignItems: "center", gap: 12, textAlign: "center", background: "var(--panel)" }}>
          <BarChart3 size={28} strokeWidth={1.5} color="#6B6B6B" />
          <span style={{ fontSize: 18, fontWeight: 500, letterSpacing: "-0.02em" }}>Process an invoice to see volumes, value and rules here</span>
          <span style={{ display: "flex", gap: 8 }}><Link className="btn btn-dark" to="/">Process invoice</Link><Link className="btn btn-light" to="/scenarios">Run all 25 test invoices</Link></span>
        </div>
      </main>
    );
  }

  const stp = d.straight_through_rate ?? 0;
  const kpis = [
    ["Invoices processed", String(d.runs), `${moneyShort(d.value.invoiced)} invoiced`],
    ["Straight through", `${Math.round(stp * 100)}%`, "approved with no person involved"],
    ["Value approved", moneyShort(d.value.approved), "ready for payment"],
    ["Value held", moneyShort(d.value.held), "waiting in a queue"],
    ["Value rejected", moneyShort(d.value.rejected), "duplicates and invalid bills stopped"],
    ["Median run", d.median_run_ms != null ? `${d.median_run_ms.toLocaleString()} ms` : "—", "all 11 stages"],
  ];
  const queueMax = Math.max(1, ...d.by_queue.map((q) => q.count));
  const ruleMax = Math.max(1, ...d.top_rules.map((r) => r.count));
  const sources = Object.entries(d.extraction_sources).sort((a, b) => b[1] - a[1]);
  const srcMax = Math.max(1, ...sources.map(([, n]) => n));

  return (
    <main className="page">
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: 20, justifyContent: "space-between" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="eyebrow">Dashboard</span>
          <h1 className="h1">{d.runs} invoice{d.runs > 1 ? "s" : ""}, {Math.round(stp * 100)}% straight through</h1>
        </div>
        <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>rules {config?.rules_version} · updated {time(new Date().toISOString())}</span>
      </div>

      <section aria-label="Key figures" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(170px,1fr))", gap: 12 }}>
        {kpis.map(([label, value, sub]) => (
          <div key={label} className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 6 }}>
            <span className="eyebrow">{label}</span>
            <span className="num" style={{ fontSize: 28, fontWeight: 500, letterSpacing: "-0.025em" }}>{value}</span>
            <span style={{ fontSize: 12.5, color: "var(--muted)" }}>{sub}</span>
          </div>
        ))}
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(min(100%,460px),1fr))", gap: 16 }}>
        <section className="card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}><h2 className="h2">Decisions</h2><span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{d.runs} runs</span></div>
          <div role="img" aria-label={DEC_ORDER.map((k) => `${d.by_decision[k] ?? 0} ${DECISION[k].label.toLowerCase()}`).join(", ")}
            style={{ display: "flex", height: 28, borderRadius: 6, overflow: "hidden", gap: 2 }}>
            {DEC_ORDER.filter((k) => d.by_decision[k]).map((k) => (
              <span key={k} title={`${DECISION[k].label}: ${d.by_decision[k]}`} onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)}
                style={{ flex: d.by_decision[k], background: DEC_COLOR[k], opacity: hover && hover !== k ? 0.35 : 1, transition: "opacity .15s" }} />
            ))}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: "8px 16px" }}>
            {DEC_ORDER.map((k) => {
              const n = d.by_decision[k] ?? 0;
              return (
                <div key={k} onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, opacity: hover && hover !== k ? 0.5 : 1 }}>
                  <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: 3, background: DEC_COLOR[k] }} />
                  <span style={{ flex: 1 }}>{DECISION[k].label}</span>
                  <span className="mono num" style={{ fontSize: 13 }}>{n}</span>
                  <span className="mono num" style={{ fontSize: 11.5, color: "var(--muted)", width: 38, textAlign: "right" }}>{Math.round((n / d.runs) * 100)}%</span>
                </div>
              );
            })}
          </div>
        </section>

        <section className="card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}><h2 className="h2">Waiting per queue</h2><Link to="/queues" className="link-quiet">Open queues</Link></div>
          {QUEUE_ORDER.map((q) => {
            const n = d.by_queue.find((x) => x.queue === q)?.count ?? 0;
            return (
              <div key={q} style={{ display: "grid", gridTemplateColumns: "150px minmax(0,1fr) 28px", gap: 10, alignItems: "center", fontSize: 13 }}>
                <span style={{ display: "flex", alignItems: "center", gap: 8 }}><span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: "50%", background: QUEUE[q].color }} />{QUEUE[q].label}</span>
                <span style={{ height: 10, background: "#F2F2F0", borderRadius: 999, display: "flex" }}><span style={{ width: `${(n / queueMax) * 100}%`, background: "#3A3A3A", borderRadius: 999 }} /></span>
                <span className="mono num" style={{ textAlign: "right" }}>{n}</span>
              </div>
            );
          })}
        </section>

        <section className="card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}><h2 className="h2">Top rules fired</h2><Link to="/rules" className="link-quiet">All rules</Link></div>
          {d.top_rules.length ? d.top_rules.slice(0, 8).map((r) => (
            <div key={r.rule} style={{ display: "grid", gridTemplateColumns: "44px minmax(0,1fr) 24px", gap: 10, alignItems: "center", fontSize: 13 }}>
              <span className="mono" style={{ fontSize: 12 }}>{r.rule}</span>
              <span style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
                <span style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", color: "#3A3A3A" }}>{r.title}</span>
                <span style={{ height: 6, background: "#F2F2F0", borderRadius: 999, display: "flex" }}><span style={{ width: `${(r.count / ruleMax) * 100}%`, background: "#1F1F1F", borderRadius: 999 }} /></span>
              </span>
              <span className="mono num" style={{ textAlign: "right" }}>{r.count}</span>
            </div>
          )) : <span style={{ fontSize: 13, color: "var(--muted)" }}>No rule has fired yet: every run so far was clean.</span>}
        </section>

        <section className="card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 14 }}>
          <h2 className="h2">Extraction sources</h2>
          {sources.map(([s, n]) => (
            <div key={s} style={{ display: "grid", gridTemplateColumns: "150px minmax(0,1fr) 28px", gap: 10, alignItems: "center", fontSize: 13 }}>
              <span className="mono" style={{ fontSize: 12 }}>{sourceLabel(s === "none" ? null : s)}</span>
              <span style={{ height: 10, background: "#F2F2F0", borderRadius: 999, display: "flex" }}><span style={{ width: `${(n / srcMax) * 100}%`, background: "#3A3A3A", borderRadius: 999 }} /></span>
              <span className="mono num" style={{ textAlign: "right" }}>{n}</span>
            </div>
          ))}
          <p style={{ margin: 0, fontSize: 12.5, color: "var(--muted)", lineHeight: 1.5 }}>Gemini answers are cached by file hash, so a re-run reads the same answer and is grounded again.</p>
          <div style={{ borderTop: "1px solid var(--line-2)", paddingTop: 12, display: "flex", flexDirection: "column", gap: 8 }}>
            <span className="eyebrow">Payment blocks</span>
            {d.payment_blocks.length ? d.payment_blocks.map((b) => (
              <div key={b.invoice_no} style={{ display: "flex", alignItems: "center", gap: 10, fontSize: 13.5, flexWrap: "wrap" }}>
                <Lock size={15} strokeWidth={1.8} color="#4338CA" />
                <span className="chip">{b.invoice_no}</span>
                <span style={{ color: "var(--muted-2)" }}>{b.vendor_id} {vendorName(b.vendor_id)}</span>
                <span style={{ flex: 1 }} />
                <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{b.reason}</span>
              </div>
            )) : <span style={{ fontSize: 13, color: "var(--muted)" }}>None.</span>}
          </div>
        </section>
      </div>

      <section className="card" style={{ overflow: "hidden" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", padding: "16px 20px 8px" }}><h2 className="h2">Recent runs</h2><Link to="/history" className="link-quiet">Run history</Link></div>
        <div style={{ overflowX: "auto" }}>
          <table className="tbl">
            <thead><tr><th>Time</th><th>Invoice</th><th>Vendor</th><th style={{ textAlign: "right" }}>Total</th><th>Decision</th><th>Owner</th></tr></thead>
            <tbody>
              {d.recent.map((r) => (
                <tr key={r.run_id} className="hov click" onClick={() => navigate(`/runs/${r.run_id}`)}>
                  <td className="mono num" style={{ fontSize: 12, color: "var(--muted)" }}>{time(r.started_at)}</td>
                  <td><Link className="chip" to={`/runs/${r.run_id}`} onClick={(e) => e.stopPropagation()}>{r.invoice_no ?? r.filename}</Link></td>
                  <td>{r.vendor_name ?? "—"}{r.vendor_confirmed === false && r.vendor_name ? <span style={{ color: "var(--muted)" }}> (unconfirmed)</span> : null}</td>
                  <td className="num" style={{ textAlign: "right" }}>{money(r.total)}</td>
                  <td>{r.decision && <span className="pill" style={decisionPill(r.decision)}>{DECISION[r.decision].short}</span>}</td>
                  <td style={{ color: "var(--muted-2)" }}>{r.owner_queue && r.decision !== "APPROVED" ? QUEUE[r.owner_queue].label : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
