import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { History } from "lucide-react";
import { api } from "../api/client";
import type { Decision, QueueName } from "../api/types";
import { useFetch } from "../lib/app-state";
import { DECISION, QUEUE, QUEUE_ORDER, dateTime, decisionPill, money } from "../lib/format";

export function HistoryPage() {
  const { data, loading } = useFetch(() => api.runs(500), []);
  const [params, setParams] = useSearchParams();
  const [dec, setDec] = useState<Decision | "all">("all");
  const [queue, setQueue] = useState<QueueName | "all">("all");
  const [vendor, setVendor] = useState("all");
  const q = params.get("q") ?? "";
  const navigate = useNavigate();

  const rows = (data ?? []).filter((r) => r.status === "finished");
  const vendors = useMemo(() => [...new Set(rows.map((r) => r.vendor_name).filter(Boolean))].sort() as string[], [rows]);
  const shown = rows.filter((r) =>
    (dec === "all" || r.decision === dec) && (queue === "all" || r.owner_queue === queue) && (vendor === "all" || r.vendor_name === vendor)
    && (!q || `${r.filename} ${r.invoice_no} ${r.vendor_name} ${r.scenario} ${r.run_id}`.toLowerCase().includes(q.toLowerCase())));

  return (
    <main className="page">
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span className="eyebrow">Run history</span>
        <h1 className="h1">Every run, with its rules version</h1>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end" }}>
        <div role="group" aria-label="Filter by decision" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {(["all", "APPROVED", "PARTIALLY_APPROVED", "ON_HOLD", "REJECTED"] as const).map((k) => (
            <button key={k} type="button" className="filter-btn" aria-pressed={dec === k} onClick={() => setDec(k)}>
              {k === "all" ? `All · ${rows.length}` : `${DECISION[k].label} · ${rows.filter((r) => r.decision === k).length}`}
            </button>
          ))}
        </div>
        <span style={{ flex: 1 }} />
        <label className="mono" style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 11, color: "var(--muted)" }}>QUEUE
          <select className="input" value={queue} onChange={(e) => setQueue(e.target.value as any)}>
            <option value="all">All queues</option>
            {QUEUE_ORDER.map((x) => <option key={x} value={x}>{QUEUE[x].label}</option>)}
          </select>
        </label>
        <label className="mono" style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 11, color: "var(--muted)" }}>VENDOR
          <select className="input" value={vendor} onChange={(e) => setVendor(e.target.value)} style={{ maxWidth: 240 }}>
            <option value="all">All vendors</option>
            {vendors.map((v) => <option key={v} value={v}>{v}</option>)}
          </select>
        </label>
        <label className="mono" style={{ display: "flex", flexDirection: "column", gap: 2, fontSize: 11, color: "var(--muted)" }}>SEARCH
          <input type="search" className="input" value={q} onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {})} placeholder="File, invoice, vendor" style={{ width: 220, padding: "0 14px" }} />
        </label>
      </div>
      {!rows.length && !loading ? (
        <div className="card" style={{ padding: "56px 24px", display: "flex", flexDirection: "column", alignItems: "center", gap: 10, textAlign: "center", background: "var(--panel)" }}>
          <History size={28} strokeWidth={1.5} color="#6B6B6B" />
          <span style={{ fontSize: 18, fontWeight: 500, letterSpacing: "-0.02em" }}>No runs yet</span>
          <span style={{ fontSize: 13.5, color: "var(--muted)" }}>Every invoice you process is kept here with its decision and rules version.</span>
          <Link className="btn btn-dark" to="/" style={{ marginTop: 6 }}>Process invoice</Link>
        </div>
      ) : (
        <section className="card" style={{ overflow: "hidden" }}>
          <div style={{ overflowX: "auto" }}>
            <table className="tbl" style={{ minWidth: 1080 }}>
              <thead><tr><th>Time</th><th>File</th><th>Invoice</th><th>Vendor</th><th style={{ textAlign: "right" }}>Total</th><th style={{ textAlign: "right" }}>Approved</th><th style={{ textAlign: "right" }}>Held</th><th>Decision</th><th>Owner</th><th>Rules</th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.run_id} className="hov click" onClick={() => navigate(`/runs/${r.run_id}`)}>
                    <td className="mono num" style={{ fontSize: 12, color: "var(--muted)", whiteSpace: "nowrap" }}>{dateTime(r.started_at)}</td>
                    <td style={{ maxWidth: 240 }}><Link to={`/runs/${r.run_id}`} onClick={(e) => e.stopPropagation()} style={{ display: "block", fontSize: 13, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", textDecoration: "none" }}>{r.filename}</Link></td>
                    <td className="mono" style={{ fontSize: 12, whiteSpace: "nowrap" }}>{r.invoice_no ?? "—"}</td>
                    <td style={{ maxWidth: 220, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{r.vendor_name ?? "—"}{r.vendor_confirmed === false && r.vendor_name ? <span style={{ color: "var(--muted)" }}> (unconfirmed)</span> : null}</td>
                    <td className="num" style={{ textAlign: "right", whiteSpace: "nowrap" }}>{money(r.total)}</td>
                    <td className="num" style={{ textAlign: "right", whiteSpace: "nowrap", color: "#145F3E" }}>{money(r.approved)}</td>
                    <td className="num" style={{ textAlign: "right", whiteSpace: "nowrap", color: "var(--muted-2)" }}>{money(r.held)}</td>
                    <td>{r.decision && <span className="pill" style={decisionPill(r.decision)}>{DECISION[r.decision].short}</span>}</td>
                    <td style={{ color: "var(--muted-2)", whiteSpace: "nowrap" }}>{r.owner_queue && r.decision !== "APPROVED" ? QUEUE[r.owner_queue].label : "—"}</td>
                    <td className="mono" style={{ fontSize: 11.5, color: "var(--muted)", whiteSpace: "nowrap" }}>{r.rules_version}</td>
                  </tr>
                ))}
                {!shown.length && <tr><td colSpan={10} style={{ textAlign: "center", color: "var(--muted)", padding: 28 }}>No run matches these filters.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="mono" style={{ padding: "10px 16px", fontSize: 11.5, color: "var(--muted)", borderTop: "1px solid var(--line)" }}>{shown.length} of {rows.length} runs · newest first · click a row to open its run</div>
        </section>
      )}
    </main>
  );
}
