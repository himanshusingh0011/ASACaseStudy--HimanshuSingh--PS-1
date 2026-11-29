import { useState } from "react";
import { ChevronRight } from "lucide-react";
import { api } from "../api/client";
import { useFetch } from "../lib/app-state";
import { money, qty } from "../lib/format";

const status = (s: string) => (s === "active" || s === "open"
  ? { color: "#177A4F", background: "#E8F5EE" } : { color: "#525252", background: "#F1F1EF" });

export function ReferencePage() {
  const { data } = useFetch(() => api.reference(), []);
  const [open, setOpen] = useState<Record<string, boolean>>({ "PO-1001": true });
  const vname = (id: string) => data?.vendors.find((v) => v.vendor_id === id)?.legal_name ?? id;

  return (
    <main className="page">
      <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 760 }}>
        <span className="eyebrow">Reference data</span>
        <h1 className="h1">Vendors &amp; purchase orders</h1>
        <p className="lead">What the agent checks every invoice against. Bank accounts are shown as the last four digits only.</p>
      </div>
      <section className="card" style={{ overflow: "hidden" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", padding: "16px 20px 6px" }}>
          <h2 className="h2">Vendors</h2>
          <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{data?.vendors.length ?? "…"} vendors · 1 legal entity · USD</span>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table className="tbl" style={{ minWidth: 900 }}>
            <thead><tr><th>ID</th><th>Legal name</th><th>Tax ID</th><th>Status</th><th>Bank</th><th>Phone on file</th><th>Terms</th></tr></thead>
            <tbody>
              {(data?.vendors ?? []).map((v) => (
                <tr key={v.vendor_id} className="hov">
                  <td className="mono" style={{ fontSize: 12 }}>{v.vendor_id}</td>
                  <td style={{ fontWeight: 500 }}>{v.legal_name}</td>
                  <td className="mono" style={{ fontSize: 12.5 }}>{v.tax_id}</td>
                  <td><span className="pill" style={status(v.status)}>{v.status}</span></td>
                  <td className="mono" style={{ fontSize: 12.5 }}>••••{v.bank_account_last4}</td>
                  <td className="mono" style={{ fontSize: 12.5 }}>{v.phone}</td>
                  <td style={{ color: "var(--muted-2)" }}>Net {v.payment_terms_days}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <h2 className="h2">Purchase orders</h2>
          <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>approved so far includes this session’s runs</span>
        </div>
        {(data?.purchase_orders ?? []).map((p) => {
          const isOpen = !!open[p.po_number];
          const used = p.lines.reduce((n, l) => n + l.approved_qty * l.unit_price, 0);
          const usedPct = p.po_value ? used / p.po_value : 0;
          return (
            <div key={p.po_number} className="card" style={{ overflow: "hidden" }}>
              <button type="button" onClick={() => setOpen((o) => ({ ...o, [p.po_number]: !isOpen }))} aria-expanded={isOpen}
                style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, width: "100%", background: "none", border: 0, padding: "14px 18px", textAlign: "left", cursor: "pointer" }}>
                <ChevronRight size={14} strokeWidth={2} color="#4A4A4A" style={{ transform: isOpen ? "rotate(90deg)" : "none", transition: "transform .15s" }} />
                <span className="mono" style={{ fontSize: 13.5, fontWeight: 500, width: 72 }}>{p.po_number}</span>
                <span style={{ flex: "1 1 220px", fontSize: 14 }}>{vname(p.vendor_id)}</span>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{p.po_date}</span>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>tax {(p.tax_rate * 100).toFixed(p.tax_rate * 100 % 1 ? 2 : 0)}%</span>
                <span style={{ width: 110, display: "flex", flexDirection: "column", gap: 4 }}>
                  <span style={{ height: 6, background: "#EDEDEA", borderRadius: 999, display: "flex" }}><span style={{ width: `${Math.min(1, usedPct) * 100}%`, background: usedPct >= 0.999 ? "#B7791F" : "#1F1F1F", borderRadius: 999 }} /></span>
                  <span className="mono num" style={{ fontSize: 10.5, color: "var(--muted)" }}>{Math.round(usedPct * 100)}% billed</span>
                </span>
                <span className="num" style={{ fontSize: 14, fontWeight: 500, width: 100, textAlign: "right" }}>{money(p.po_value)}</span>
                <span className="pill" style={status(p.status)}>{p.status}</span>
              </button>
              {isOpen && (
                <div style={{ borderTop: "1px solid var(--line)", overflowX: "auto" }}>
                  <table className="tbl" style={{ minWidth: 820 }}>
                    <thead><tr><th style={{ width: 40 }}>#</th><th>SKU</th><th>Description</th><th style={{ textAlign: "right" }}>PO qty</th><th style={{ textAlign: "right" }}>Approved so far</th><th style={{ textAlign: "right" }}>Open</th><th style={{ textAlign: "right" }}>Unit</th><th style={{ width: 220 }}>Capacity</th></tr></thead>
                    <tbody>
                      {p.lines.map((l) => {
                        const k = l.qty ? l.approved_qty / l.qty : 0;
                        return (
                          <tr key={l.line_no}>
                            <td className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{l.line_no}</td>
                            <td className="mono" style={{ fontSize: 12 }}>{l.sku}</td>
                            <td>{l.description}</td>
                            <td className="num" style={{ textAlign: "right" }}>{qty(l.qty)}</td>
                            <td className="num" style={{ textAlign: "right" }}>{qty(l.approved_qty)}</td>
                            <td className="num" style={{ textAlign: "right", fontWeight: 500 }}>{qty(l.open_qty)}</td>
                            <td className="num" style={{ textAlign: "right", color: "var(--muted-2)" }}>{money(l.unit_price)}</td>
                            <td>
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                <span style={{ flex: 1, height: 8, background: "#EDEDEA", borderRadius: 999, display: "flex" }}><span style={{ width: `${Math.min(1, k) * 100}%`, background: k >= 0.999 ? "#B7791F" : "#1F8A5B", borderRadius: 999 }} /></span>
                                <span className="mono num" style={{ fontSize: 11.5, width: 38, textAlign: "right" }}>{Math.round(k * 100)}%</span>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          );
        })}
      </section>
    </main>
  );
}
