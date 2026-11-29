import { Check, Minus } from "lucide-react";
import type { FieldValue, RunResult } from "../../api/types";
import { money, qty } from "../../lib/format";

const ORDER = [
  "vendor_name", "vendor_address", "vendor_tax_id", "bill_to_name", "invoice_number", "invoice_date", "due_date",
  "po_reference", "delivery_reference", "delivery_date", "service_period", "currency", "subtotal", "tax_rate",
  "tax_amount", "shipping", "total", "bank_name", "bank_account", "bank_routing", "notes_text",
];
const MONEY = new Set(["subtotal", "tax_amount", "shipping", "total"]);

const show = (f: FieldValue, v: any) => {
  if (v == null || v === "") return "—";
  if (MONEY.has(f.name) && typeof v === "number") return money(v);
  if (f.name === "tax_rate" && typeof v === "number") return `${(v * 100).toFixed(v * 100 % 1 ? 2 : 0)}%`;
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
};

export function ValuesTable({ result, lit, onHover }: { result: RunResult; lit: string[]; onHover: (k: string[]) => void }) {
  const inv = result.invoice;
  if (!inv) {
    return <div className="card" style={{ padding: 28, textAlign: "center", color: "var(--muted)", fontSize: 14 }}>Nothing was extracted from this file, so there are no values to show.</div>;
  }
  const fields = ORDER.map((k) => inv.fields[k]).filter((f): f is FieldValue => !!f && (f.value != null || f.model_value != null || f.critical));
  const s7 = result.stages.find((s) => s.key === "S7")?.summary;
  const openOf = (index: number) => (s7?.lines ?? []).find((l: any) => l.line === index);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card" style={{ overflowX: "auto" }}>
        <table className="tbl">
          <thead><tr><th>Field</th><th>Value</th><th>On page</th><th style={{ textAlign: "right" }}>Conf.</th><th>Confirmed by</th></tr></thead>
          <tbody>
            {fields.map((f) => {
              const key = `f:${f.name}`;
              const changed = f.model_value != null && f.value != null && JSON.stringify(f.model_value) !== JSON.stringify(f.value)
                && !(typeof f.value === "string" && String(f.model_value).replace(/\s/g, "") === f.value.replace(/\s/g, ""));
              return (
                <tr key={f.name} className={`hov${lit.includes(key) ? " lit" : ""}`} onMouseEnter={() => onHover([key])} onMouseLeave={() => onHover([])}
                  style={changed ? { background: "#FFFAF0" } : undefined}>
                  <td className="mono" style={{ fontSize: 12, color: "var(--muted-2)", whiteSpace: "nowrap" }}>{f.name}{f.critical && <span title="critical: must be found on the page" style={{ color: "#B7791F" }}> *</span>}</td>
                  <td className="num" style={{ maxWidth: 300 }}>
                    {changed && <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, color: "#7A7A7A" }}><s>{show(f, f.model_value)}</s><span className="mono" style={{ fontSize: 10, letterSpacing: ".04em", border: "1px solid #E2E2E2", borderRadius: 4, padding: "0 4px" }}>AI READ</span></span>}
                    <span style={{ fontWeight: 500, overflowWrap: "anywhere" }}>{show(f, f.value)}</span>
                    {f.notes?.length > 0 && <span style={{ display: "block", fontSize: 11.5, color: "var(--muted)", lineHeight: 1.4 }}>{f.notes.join(" · ")}</span>}
                  </td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {f.grounded
                      ? <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: f.where?.match && f.where.match !== "exact" ? "#8F5A12" : "#177A4F" }}><Check size={13} strokeWidth={2.2} />{f.where?.source ?? "found"}</span>
                      : <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: f.critical ? "#B23A0A" : "var(--muted)" }}><Minus size={13} />not on page</span>}
                  </td>
                  <td className="mono num" style={{ textAlign: "right", fontSize: 12 }}>{f.confidence != null ? f.confidence.toFixed(2) : "—"}</td>
                  <td><span style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>{(f.confirmed_by ?? []).map((b) => <span key={b} className="chip" style={{ fontSize: 11, lineHeight: "18px" }}>{b}</span>)}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <span className="eyebrow">Line items</span>
      <div className="card" style={{ overflowX: "auto" }}>
        <table className="tbl">
          <thead><tr><th>SKU</th><th>Description</th><th style={{ textAlign: "right" }}>Qty</th><th style={{ textAlign: "right" }}>Unit</th><th style={{ textAlign: "right" }}>Amount</th><th>PO line</th><th>Open qty before this invoice</th></tr></thead>
          <tbody>
            {inv.lines.map((l) => {
              const key = `l:${l.index}`;
              const o = openOf(l.index);
              const poQty = l.po_line?.qty ?? o?.po_qty;
              const open = o?.open_qty;
              const used = poQty ? Math.max(0, Math.min(1, (poQty - (open ?? poQty)) / poQty)) : 0;
              return (
                <tr key={l.index} className={`hov${lit.includes(key) ? " lit" : ""}`} onMouseEnter={() => onHover([key])} onMouseLeave={() => onHover([])}>
                  <td className="mono" style={{ fontSize: 12 }}>{l.sku ?? "—"}</td>
                  <td>{l.description}</td>
                  <td className="num" style={{ textAlign: "right" }}>{qty(l.qty)}</td>
                  <td className="num" style={{ textAlign: "right" }}>{money(l.unit_price)}</td>
                  <td className="num" style={{ textAlign: "right", fontWeight: 500 }}>{money(l.amount)}</td>
                  <td>
                    {l.po_line ? <span className="chip" style={{ fontSize: 11, lineHeight: "18px" }}>{l.po_line.po_number} · L{l.po_line.line_no}</span> : <span style={{ fontSize: 12, color: "var(--muted)" }}>not matched</span>}
                    {l.match && <span style={{ display: "block", fontSize: 11.5, color: "var(--muted)", marginTop: 3 }}>by {l.match.by} · {l.match.score.toFixed(2)}</span>}
                  </td>
                  <td style={{ minWidth: 150 }}>
                    {poQty ? (
                      <>
                        <div style={{ display: "flex", height: 6, borderRadius: 999, overflow: "hidden", background: "#EDEDEA", margin: "6px 0 4px" }}><span style={{ width: `${used * 100}%`, background: "#9A9A96" }} /></div>
                        <span className="mono num" style={{ fontSize: 11.5, color: "var(--muted)" }}>{qty(open)} open of {qty(poQty)}</span>
                      </>
                    ) : <span style={{ fontSize: 12, color: "var(--muted)" }}>—</span>}
                  </td>
                </tr>
              );
            })}
            {!inv.lines.length && <tr><td colSpan={7} style={{ color: "var(--muted)", textAlign: "center" }}>No line items extracted.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
