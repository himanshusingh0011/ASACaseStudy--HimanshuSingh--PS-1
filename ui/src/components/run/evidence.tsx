import type { CSSProperties, ReactNode } from "react";
import { Check, Lock, Pause, Phone, ShieldAlert, X } from "lucide-react";
import type { Finding, RunResult } from "../../api/types";
import { money, qty, sourceLabel } from "../../lib/format";

type Props = { f: Finding; result: RunResult };
type Renderer = (p: Props) => ReactNode;

const ok = (text: ReactNode) => <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 12.5, color: "#177A4F" }}><Check size={13} strokeWidth={2.2} />{text}</span>;
const bad = (text: ReactNode) => <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 12.5, color: "#B23A0A" }}><X size={13} strokeWidth={2.2} />{text}</span>;
const same = (text = "same") => <span className="pill" style={{ background: "#E8F5EE", color: "#145F3E" }}>{text}</span>;
const diff = (text = "differs") => <span className="pill" style={{ background: "#F1F1EF", color: "#525252" }}>{text}</span>;
const field = (r: RunResult, name: string) => r.invoice?.fields?.[name]?.value;
const findingOf = (r: RunResult, rule: string) => r.stages.flatMap((s) => s.findings).find((x) => x.rule === rule);

// ---------------------------------------------------------------- R44 over-billing across invoices (EC1)
const R44: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const lines = (ev.lines ?? []) as any[];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {lines.map((l) => {
        const inv = result.invoice?.lines.find((x) => x.index === l.line);
        const before = l.approved_before ?? 0, fit = l.approvable_qty ?? 0, excess = l.excess_qty ?? 0;
        const scale = Math.max(before + (l.this_invoice ?? fit + excess), l.po_qty) || 1;
        const w = (v: number) => `${(v / scale) * 100}%`;
        const unit = excess ? l.excess_value / excess : inv?.unit_price ?? 0;
        return (
          <div key={l.line} style={{ display: "flex", flexDirection: "column", gap: 7 }}>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: 8, fontSize: 13 }}>
              <span className="chip" style={{ background: "#FFFFFF", border: "1px solid var(--line)" }}>{l.sku}</span>
              <span>{inv?.description ?? `Line ${l.line}`}</span>
              <span style={{ flex: 1 }} />
              <span className="mono num" style={{ fontSize: 12, color: "var(--muted)" }}>{qty(before)} + {qty(l.this_invoice)} = {qty(before + l.this_invoice)} vs PO {qty(l.po_qty)}</span>
            </div>
            <div style={{ position: "relative", paddingTop: 16 }}>
              <span className="mono" style={{ position: "absolute", top: 0, left: w(l.po_qty), transform: "translateX(-50%)", fontSize: 10.5, whiteSpace: "nowrap" }}>PO {qty(l.po_qty)}</span>
              <div role="img" aria-label={`${l.sku}: ${before} approved before, ${fit} of this invoice fit, ${excess} beyond the PO quantity ${l.po_qty}`}
                style={{ display: "flex", height: 22, borderRadius: 6, overflow: "hidden", background: "#F2F2F0" }}>
                {before > 0 && <span className="mono num" style={{ width: w(before), background: "#DEDEDB", color: "#3A3A3A", fontSize: 11, display: "flex", alignItems: "center", paddingLeft: 8, boxShadow: "inset -2px 0 0 #FAFAF9", whiteSpace: "nowrap", overflow: "hidden" }}>{qty(before)} before</span>}
                {fit > 0 && <span className="mono num" style={{ width: w(fit), background: "#1F8A5B", color: "#FFFFFF", fontSize: 11, display: "flex", alignItems: "center", paddingLeft: 8, boxShadow: "inset -2px 0 0 #FAFAF9", whiteSpace: "nowrap", overflow: "hidden" }}>{qty(fit)} fit</span>}
                {excess > 0 && <span style={{ width: w(excess), background: "repeating-linear-gradient(135deg,#B7791F 0 4px,#E0B062 4px 7px)" }} />}
              </div>
              <span aria-hidden="true" style={{ position: "absolute", top: 13, bottom: -4, left: w(l.po_qty), width: 2, marginLeft: -1, background: "#1F1F1F", borderRadius: 1 }} />
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, fontSize: 12, color: "var(--muted)" }}>
              {(l.prior_invoices ?? []).length > 0 && <><span>Approved before on</span>{l.prior_invoices.map((p: string) => <span key={p} className="chip" style={{ fontSize: 11.5 }}>{p}</span>)}</>}
              <span style={{ flex: 1 }} />
              {excess > 0 && <span className="num" style={{ color: "#6E4508", fontWeight: 500 }}>{qty(excess)} excess × {money(unit)} = {money(l.excess_value)}</span>}
            </div>
          </div>
        );
      })}
      <div className="mono" style={{ display: "flex", flexWrap: "wrap", gap: 14, fontSize: 11.5, color: "var(--muted-2)" }}>
        <Legend swatch={{ background: "#DEDEDB" }}>Approved before</Legend>
        <Legend swatch={{ background: "#1F8A5B" }}>This invoice · fits</Legend>
        <Legend swatch={{ background: "repeating-linear-gradient(135deg,#B7791F 0 3px,#E0B062 3px 5px)" }}>This invoice · excess</Legend>
        <Legend swatch={{ background: "#1F1F1F", width: 2, height: 12 }}>PO quantity</Legend>
      </div>
      {ev.held_amount != null && (
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, padding: "12px 14px", background: "#FFFFFF", border: "1px solid var(--line)", borderRadius: 10, fontSize: 13.5 }}>
          <span className="num">Excess {lines.filter((l) => l.excess_value).map((l) => money(l.excess_value)).join(" + ")} = {money(ev.excess_pre_tax)}</span>
          <span style={{ color: "var(--faint)" }} aria-hidden="true">+</span>
          <span className="num">Tax {Math.round((ev.tax_rate ?? 0) * 100)}% {money(ev.held_amount - ev.excess_pre_tax)}</span>
          <span style={{ color: "var(--faint)" }} aria-hidden="true">=</span>
          <span className="num" style={{ fontWeight: 600, color: "#6E4508", background: "#FDF3E1", borderRadius: 8, padding: "2px 10px" }}>{money(ev.held_amount)} held</span>
          {ev.policy && <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>policy: {ev.policy}</span>}
        </div>
      )}
    </div>
  );
};

function Legend({ swatch, children }: { swatch: CSSProperties; children: ReactNode }) {
  return <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 12, height: 8, borderRadius: 2, ...swatch }} />{children}</span>;
}

// ---------------------------------------------------------------- R12 conflicting readings, settled by vote (EC7)
function digitsDiff(a: string, b: string, tone: "bad" | "good") {
  if (a.length !== b.length) return <>{a}</>;
  return <>{[...a].map((ch, i) => ch === b[i] ? ch : (
    <span key={i} style={tone === "bad"
      ? { color: "#B23A0A", background: "#FDECE4", outline: "1.5px solid #C2410C", borderRadius: 3, padding: "0 1px" }
      : { color: "#145F3E", background: "#E8F5EE", outline: "1.5px solid #1F8A5B", borderRadius: 3, padding: "0 1px" }}>{ch}</span>
  ))}</>;
}

const R12: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const rd = ev.readings ?? {};
  const fv = result.invoice?.fields?.[ev.field];
  const agreeing: string[] = ev.agreeing ?? [];
  const fm = (v: any) => (typeof v === "number" ? money(v) : String(v ?? "—"));
  const rows = [
    { key: "model", label: "AI model", sub: sourceLabel(result.extraction_meta?.source), v: rd.model },
    { key: "page", label: `Page (${rd.page_source ?? "text"})`, sub: fv?.page_text ? `printed “${fv.page_text}”` : "printed on the page", v: rd.page },
    { key: "arithmetic", label: "Invoice arithmetic", sub: subtotalPlusTax(result), v: rd.arithmetic },
  ];
  const agrees = (k: string) => agreeing.includes(k === "page" ? rd.page_source ?? "page" : k) || (k === "page" && agreeing.some((a) => ["ocr", "text layer", "page"].includes(a)));
  const losers = rows.filter((r) => !agrees(r.key));
  const winners = rows.filter((r) => agrees(r.key));
  const accepted = fm(ev.accepted);
  const Row = ({ r, win }: { r: typeof rows[number]; win: boolean }) => (
    <div style={{ display: "flex", alignItems: "center", gap: 12, background: "#FFFFFF", border: win ? "1.5px solid #A9D3BE" : "1px solid var(--line)", borderRadius: 12, padding: "12px 16px", opacity: win ? 1 : 0.9 }}>
      <span style={{ width: 132, display: "flex", flexDirection: "column" }}>
        <span style={{ fontSize: 13.5, fontWeight: 500 }}>{r.label}</span>
        <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{r.sub}</span>
      </span>
      <span className="mono num" style={{ fontSize: 24, color: win ? "#1F1F1F" : "#7A7A7A", letterSpacing: "-0.01em" }}>
        {r.v == null ? "—" : digitsDiff(fm(r.v), win ? fm(losers[0]?.v) : accepted, win ? "good" : "bad")}
      </span>
    </div>
  );
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {losers.map((r) => (
        <div key={r.key} style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
          <div style={{ flex: "1 1 300px" }}><Row r={r} win={false} /></div>
          <span style={{ flex: "0 1 200px", fontSize: 12.5, color: "var(--muted)", lineHeight: 1.45 }}>Outvoted: no other reading agrees.</span>
        </div>
      ))}
      <div style={{ display: "flex", gap: 12, alignItems: "stretch", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 300px", display: "flex", flexDirection: "column", gap: 8 }}>{winners.map((r) => <Row key={r.key} r={r} win />)}</div>
        {winners.length > 1 && <div aria-hidden="true" style={{ flex: "0 0 14px", border: "2px solid #1F8A5B", borderLeft: 0, borderRadius: "0 10px 10px 0", margin: "22px 0" }} />}
        <div style={{ flex: "0 1 200px", alignSelf: "center", display: "flex", flexDirection: "column", gap: 4 }}>
          <span style={{ fontSize: 13, color: "var(--ink-2)", lineHeight: 1.45 }}>{winners.length} independent readings agree</span>
          <span className="num" style={{ fontSize: 17, fontWeight: 600, color: "#145F3E" }}>→ {accepted} used</span>
        </div>
      </div>
      {fv && <div className="mono" style={{ display: "flex", flexWrap: "wrap", gap: 14, fontSize: 11.5, color: "var(--muted-2)", paddingTop: 6 }}>
        {fv.confidence != null && <span>AI confidence {fv.confidence.toFixed(2)}</span>}
        {fv.where?.match && <span>match: {fv.where.match}</span>}
      </div>}
    </div>
  );
};

function subtotalPlusTax(r: RunResult) {
  const s = field(r, "subtotal"), t = field(r, "tax_amount"), sh = field(r, "shipping");
  if (s == null) return "lines + tax";
  return [s, t, sh].filter((v) => v != null && v !== 0).map((v) => money(v).slice(1)).join(" + ");
}

// ---------------------------------------------------------------- R34 look-alike characters (EC6)
const R34: Renderer = ({ f }) => {
  const ev = f.evidence;
  const name: string = ev.name ?? "";
  const foreign = (ev.words ?? []).flatMap((w: any) => w.foreign_chars ?? []);
  const chars = new Set(foreign.map((c: any) => c.char));
  const first = foreign[0];
  const latin: Record<string, [string, string]> = { "а": ["a", "U+0061"], "е": ["e", "U+0065"], "о": ["o", "U+006F"], "р": ["p", "U+0070"], "с": ["c", "U+0063"], "х": ["x", "U+0078"], "і": ["i", "U+0069"], "у": ["y", "U+0079"] };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="mono" aria-label={`${name}: contains ${foreign.length} character(s) from another alphabet`} style={{ fontSize: 28, letterSpacing: ".01em", lineHeight: 1.3, overflowWrap: "anywhere" }}>
        {[...name].map((ch, i) => chars.has(ch)
          ? <span key={i} title={`${first?.unicode} ${first?.name}`} style={{ display: "inline-block", outline: "2px solid #C2410C", outlineOffset: 1, borderRadius: 4, background: "#FDECE4", color: "#9A3412", padding: "0 1px" }}>{ch}</span>
          : ch)}
      </div>
      {first && (
        <>
          <span className="mono" style={{ alignSelf: "flex-start", background: "#1F1F1F", color: "#FFFFFF", borderRadius: 8, padding: "6px 10px", fontSize: 12 }}>{first.char}  {first.unicode} {first.name}</span>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 10 }}>
            <div style={{ background: "#FFFFFF", border: "1.5px solid #E9B8A3", borderRadius: 12, padding: "12px 14px", display: "flex", gap: 14, alignItems: "center" }}>
              <span className="mono" style={{ fontSize: 40, lineHeight: 1, color: "#9A3412", width: 34, textAlign: "center" }}>{first.char}</span>
              <span style={{ display: "flex", flexDirection: "column", gap: 2 }}><span className="eyebrow">On invoice</span><span className="mono" style={{ fontSize: 13 }}>{first.unicode}</span><span style={{ fontSize: 12.5, color: "var(--muted-2)" }}>{cap(first.name)}</span></span>
            </div>
            {latin[first.char] && (
              <div style={{ background: "#FFFFFF", border: "1px solid var(--line)", borderRadius: 12, padding: "12px 14px", display: "flex", gap: 14, alignItems: "center" }}>
                <span className="mono" style={{ fontSize: 40, lineHeight: 1, width: 34, textAlign: "center" }}>{latin[first.char][0]}</span>
                <span style={{ display: "flex", flexDirection: "column", gap: 2 }}><span className="eyebrow">Expected</span><span className="mono" style={{ fontSize: 13 }}>{latin[first.char][1]}</span><span style={{ fontSize: 12.5, color: "var(--muted-2)" }}>Latin small letter {latin[first.char][0]}</span></span>
              </div>
            )}
          </div>
        </>
      )}
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, fontSize: 12.5, color: "var(--muted-2)" }}>
        {(ev.words ?? []).map((w: any) => (
          <span key={w.word} style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
            <span>Word</span><span className="chip">{w.word}</span><span>scripts</span>
            {w.scripts.map((s: string) => <span key={s} className="chip" style={s !== "LATIN" ? { background: "#FDECE4", color: "#9A3412" } : undefined}>{s}</span>)}
          </span>
        ))}
      </div>
      <p style={{ margin: 0, fontSize: 20, fontWeight: 500, letterSpacing: "-0.02em" }}>Looks identical. It isn’t.</p>
    </div>
  );
};
const cap = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

// ---------------------------------------------------------------- R33 identity check (EC6)
const R33: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const s6 = result.stages.find((s) => s.key === "S6")?.summary ?? {};
  const legal = s6.legal_name ?? ev.candidate;
  const printed = field(result, "vendor_name") ?? s6.name_on_invoice;
  const taxOk = ev.tax_id_on_invoice && ev.tax_id_on_file && ev.tax_id_on_invoice === ev.tax_id_on_file;
  const bankOk = ev.bank_on_invoice && ev.bank_on_file_last4 && String(ev.bank_on_invoice).endsWith(ev.bank_on_file_last4);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="white-box" style={{ overflowX: "auto" }}>
        <table className="tbl">
          <thead><tr><th style={{ width: 110 }} /><th>On invoice</th><th>{legal} on file · {ev.candidate}</th><th style={{ width: 100 }}>Result</th></tr></thead>
          <tbody>
            <tr><td style={{ color: "var(--muted)" }}>Name</td><td>{printed}</td><td>{legal}</td><td><span className="pill" style={{ color: "#8F5A12", background: "#FDF3E1" }}>≈ {(ev.name_score / 100).toFixed(2)}</span></td></tr>
            <tr><td style={{ color: "var(--muted)" }}>Tax ID</td><td className="mono" style={{ fontSize: 12.5 }}>{ev.tax_id_on_invoice ?? "—"}</td><td className="mono" style={{ fontSize: 12.5 }}>{ev.tax_id_on_file ?? "—"}</td><td>{taxOk ? ok("match") : bad("no match")}</td></tr>
            <tr><td style={{ color: "var(--muted)" }}>Bank account</td><td className="mono" style={{ fontSize: 12.5 }}>{ev.bank_on_invoice ?? "—"}</td><td className="mono" style={{ fontSize: 12.5 }}>{ev.bank_on_file_last4 ? `••••${ev.bank_on_file_last4}` : "—"}</td><td>{bankOk ? ok("match") : bad("no match")}</td></tr>
          </tbody>
        </table>
      </div>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-start", background: "#EEF0FE", borderRadius: 10, padding: "12px 14px", color: "#2E2A8A", fontSize: 13.5, lineHeight: 1.5 }}>
        <ShieldAlert size={16} strokeWidth={1.8} style={{ flex: "0 0 16px", marginTop: 2 }} />
        <span><b style={{ fontWeight: 600 }}>Verdict:</b> the name resembles a known vendor, but no hard identifier matches → possible impersonation. A name alone never confirms who is billing.</span>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- R03 edited PDF (EC2)
const R03: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  if (!ev.hidden_original) return <Generic f={f} result={result} />;
  const r31 = findingOf(result, "R31")?.evidence;
  const onFile = r31?.on_file_last4;
  const hiddenMatches = onFile && String(ev.hidden_original).endsWith(onFile);
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 10 }}>
        <div className="white-box" style={{ padding: "12px 14px", display: "flex", flexDirection: "column", gap: 4 }}>
          <span className="eyebrow">Visible on page</span>
          <span className="mono" style={{ fontSize: 20, overflowWrap: "anywhere" }}>{ev.visible_replacement}</span>
          {onFile ? bad("not the account on file") : <span style={{ fontSize: 12.5, color: "var(--muted)" }}>painted on top</span>}
        </div>
        <div style={{ background: "#FFFFFF", border: "1.5px solid #E9B8A3", borderRadius: 12, padding: "12px 14px", display: "flex", flexDirection: "column", gap: 4 }}>
          <span className="eyebrow">Hidden under a white box</span>
          <span className="mono" style={{ fontSize: 20, overflowWrap: "anywhere" }}>{ev.hidden_original}</span>
          {hiddenMatches ? ok(`matches ••••${onFile} on file`) : <span style={{ fontSize: 12.5, color: "var(--muted)" }}>still inside the file</span>}
        </div>
      </div>
      {r31?.invoice_note && <blockquote style={{ margin: 0, padding: "10px 14px", borderRadius: 10, background: "#FFFFFF", border: "1px solid var(--line)", fontSize: 14, color: "#3A3A3A" }}>Invoice note: <i>“{r31.invoice_note}”</i></blockquote>}
      {r31?.phone_on_file && (
        <div style={{ display: "flex", gap: 10, alignItems: "center", background: "#111111", color: "#FFFFFF", borderRadius: 10, padding: "12px 14px", fontSize: 14 }}>
          <Phone size={16} strokeWidth={1.8} />
          <span>Call <b style={{ fontWeight: 600 }}>{r31.phone_on_file}</b> (the number on file), never a number on the invoice.</span>
        </div>
      )}
      <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>Page {ev.page} · the covered box is drawn on the document, hatched red →</span>
    </div>
  );
};

// ---------------------------------------------------------------- R04 hidden instructions (EC5)
const R04: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const spans = (ev.spans ?? (ev.text ? [ev] : [])) as any[];
  const text: string = ev.combined_text ?? spans.map((s) => s.text).join(" ");
  if (!text) return <Generic f={f} result={result} />;
  const reasons = [...new Set(spans.flatMap((s) => s.reasons ?? []))];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 10 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span className="eyebrow">What a person sees</span>
          <div style={{ minHeight: 118, background: "#FFFFFF", border: "1px solid var(--line)", borderRadius: 10, padding: 12, fontFamily: "Helvetica, Arial, sans-serif", fontSize: 11, color: "#3A3A3A", display: "flex", flexDirection: "column", gap: 6 }}>
            <span>Thank you for your business.</span>
            <span style={{ flex: 1, border: "1px dashed #E5E5E5", borderRadius: 4 }} />
            <span style={{ color: "#8A8A8A", fontSize: 10 }}>Page {spans[0]?.page ?? 1} · nothing visible here</span>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span className="eyebrow">What the file contains</span>
          <div style={{ minHeight: 118, background: "#18181A", borderRadius: 10, padding: 12, display: "flex", alignItems: "center" }}>
            <span className="mono" style={{ fontSize: 12, lineHeight: 1.6, color: "#F5F5F4" }}><span style={{ background: "#2A2A2E", padding: "1px 3px", boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone" }}>{text}</span></span>
          </div>
        </div>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 500, color: "#145F3E", background: "#E8F5EE", borderRadius: 999, padding: "0 10px", lineHeight: "26px" }}><Check size={13} strokeWidth={2.2} />Removed before the AI saw the document</span>
        {reasons.map((r) => <span key={r} className="chip">{r}</span>)}
        {spans[0]?.bbox && <span className="chip">page {spans[0].page} · y {Math.round(spans[0].bbox[1])}</span>}
      </div>
      <p style={{ margin: 0, fontSize: 13, color: "var(--muted-2)", lineHeight: 1.5 }}>The AI never received this text, and it couldn’t have approved anything anyway: rules decide. The attempt itself is why the invoice goes to Fraud Review.</p>
    </div>
  );
};

// ---------------------------------------------------------------- R50 / R51 / R52 / R53 duplicates (EC4)
const Duplicate: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  if (!ev.earlier_invoice) return <Generic f={f} result={result} />;
  const thisNo = field(result, "invoice_number"), thisTotal = field(result, "total"), thisDate = field(result, "invoice_date");
  const thisDn = field(result, "delivery_reference");
  const norm = (s: any) => String(s ?? "").replace(/[^A-Za-z0-9]/g, "").replace(/^INV/i, "").toUpperCase();
  const rows: [string, ReactNode, ReactNode, ReactNode][] = [
    ["Number", thisNo, ev.earlier_invoice, norm(thisNo) === norm(ev.earlier_invoice) ? <>{same()}<span style={{ display: "block", fontSize: 11, color: "var(--muted)", marginTop: 3 }}>both → {norm(thisNo)}</span></> : diff()],
    ["Amount", money(thisTotal), money(ev.earlier_total), Math.abs((thisTotal ?? 0) - (ev.earlier_total ?? -1)) < 0.01 ? same() : diff()],
    ["Invoice date", thisDate, ev.earlier_date, thisDate === ev.earlier_date ? same() : diff(String(thisDate).slice(0, 4) !== String(ev.earlier_date).slice(0, 4) ? "other year" : "differs")],
  ];
  if (ev.matched_on) rows.push(["Matched on", thisDn ?? "—", ev.matched_on, same()]);
  const verdict = f.rule === "R50" && f.severity === "REJECT" ? { text: "Same invoice → Reject", c: "#B23A0A" }
    : f.rule === "R50" ? { text: "Same number, different year → Hold, not reject", c: "#3730A3" }
    : f.rule === "R51" ? { text: "Same delivery → Hold", c: "#3730A3" }
    : f.rule === "R52" ? { text: `Look-alike, and ${ev.po ?? "the PO"} has no room left → Hold`, c: "#3730A3" }
    : { text: "Look-alike with no delivery evidence → Hold", c: "#3730A3" };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="white-box" style={{ overflowX: "auto" }}>
        <table className="tbl">
          <thead><tr><th style={{ width: 110 }} /><th>This invoice</th><th>Earlier invoice{ev.earlier_paid ? " · paid" : ""}</th><th style={{ width: 96 }} /></tr></thead>
          <tbody>
            {rows.map(([k, a, b, c]) => <tr key={k}><td style={{ color: "var(--muted)" }}>{k}</td><td className="mono" style={{ fontSize: 12.5 }}>{a ?? "—"}</td><td className="mono" style={{ fontSize: 12.5 }}>{b ?? "—"}</td><td>{c}</td></tr>)}
            <tr><td style={{ color: "var(--muted)" }}>Status</td><td style={{ fontSize: 12.5 }}>this run</td><td style={{ fontSize: 12.5 }}>{ev.earlier_decision?.toLowerCase().replace("_", " ")}{ev.earlier_paid ? ` · paid ${ev.earlier_paid}` : ""}</td><td /></tr>
          </tbody>
        </table>
      </div>
      <span style={{ fontSize: 13.5, fontWeight: 600, color: verdict.c }}>{verdict.text}</span>
    </div>
  );
};

// ---------------------------------------------------------------- R41 PO inference (EC3a / EC3b)
const R41: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const cands = (ev.candidates ?? []) as any[];
  if (!cands.length) return <Generic f={f} result={result} />;
  const threshold = 0.85, minMargin = 0.15;
  const margin = ev.margin ?? (cands.length > 1 ? cands[0].score - cands[1].score : cands[0].score);
  const clear = cands[0].score >= threshold && margin >= minMargin;
  return (
    <div className="white-box" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <span className="eyebrow">Candidate POs</span>
        <span className="mono" style={{ fontSize: 10.5, color: "var(--muted)" }}>| threshold {threshold} · margin {minMargin}</span>
      </div>
      {cands.slice(0, 5).map((c, i) => (
        <div key={c.po_number} style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
            <span className="mono" style={{ fontSize: 12.5, fontWeight: 500 }}>{c.po_number}</span>
            {c.remaining_value != null && <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{money(c.remaining_value)} open</span>}
            <span style={{ flex: 1 }} />
            <span className="mono num" style={{ fontSize: 12.5 }}>{c.score.toFixed(2)}</span>
          </div>
          <div style={{ position: "relative", height: 10, background: "#EDEDEA", borderRadius: 999 }}>
            <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${c.score * 100}%`, background: clear ? (i === 0 ? "#1F8A5B" : "#BDBDBA") : "#4F46E5", opacity: clear || i < 3 ? 1 : 0.5, borderRadius: 999 }} />
            <span aria-hidden="true" style={{ position: "absolute", left: `${threshold * 100}%`, top: -4, bottom: -4, width: 2, background: "#1F1F1F" }} />
          </div>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            {Object.entries(c.parts ?? {}).map(([k, v]) => <span key={k} className="chip" style={{ fontSize: 10.5, lineHeight: "17px" }}>{k} {(v as number).toFixed(2)}</span>)}
          </div>
        </div>
      ))}
      <div style={{ display: "flex", flexDirection: "column", gap: 4, paddingTop: 6, borderTop: "1px solid var(--line-2)" }}>
        <span className="mono" style={{ fontSize: 11.5, color: "var(--muted-2)" }}>
          top {cands[0].score.toFixed(2)} {cands[0].score >= threshold ? "≥" : "<"} {threshold} · margin {margin.toFixed(2)} {margin >= minMargin ? "≥" : "<"} {minMargin}
        </span>
        {clear
          ? <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "#145F3E" }}><Check size={13} strokeWidth={2.2} />Inferred {cands[0].po_number}</span>
          : <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13.5, fontWeight: 600, color: "#3730A3" }}><Pause size={13} strokeWidth={2.2} />Procurement must choose</span>}
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- R61 split billing (EC8)
const R61: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  const ceiling: number = ev.ceiling ?? 25000;
  const [lo] = ev.band ?? [ceiling * 0.75, ceiling];
  const bars = [
    ...(ev.group ?? []).map((g: any) => ({ no: g.invoice_no, date: g.date, total: g.total, mine: false })),
    { no: field(result, "invoice_number") ?? "this invoice", date: field(result, "invoice_date"), total: field(result, "total") ?? 0, mine: true },
  ];
  const combined = ev.combined ?? bars.reduce((n, b) => n + b.total, 0);
  const max = Math.max(combined, ceiling) * 1.12;
  const H = 200;
  const h = (v: number) => (v / max) * H;
  const slot = 70 / (bars.length + 1);
  const days = bars.length > 1 && bars[0].date && bars[bars.length - 1].date
    ? Math.round(Math.abs(new Date(bars[bars.length - 1].date).getTime() - new Date(bars[0].date).getTime()) / 86400000) : null;
  const fmtDate = (d?: string) => (d ? new Date(d).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "");
  const colors = ["#9A9A96", "#4F46E5", "#6D66EA"];
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="white-box" style={{ padding: "16px 16px 12px" }}>
        <div role="img" aria-label={`${bars.map((b) => `${b.no} ${money(b.total, 0)}`).join(", ")}; each under the ${money(ceiling, 0)} ceiling, combined ${money(combined, 0)}`}
          style={{ position: "relative", height: H, marginLeft: 56, borderBottom: "1px solid #D4D4D4" }}>
          <span className="mono" style={{ position: "absolute", left: -56, bottom: h(ceiling) - 6, fontSize: 10.5, color: "var(--muted)" }}>{money(ceiling, 0)}</span>
          <span className="mono" style={{ position: "absolute", left: -56, bottom: -6, fontSize: 10.5, color: "var(--muted)" }}>$0</span>
          <span aria-hidden="true" style={{ position: "absolute", left: 0, right: 0, bottom: h(lo), height: h(ceiling) - h(lo), background: "rgba(79,70,229,.07)" }} />
          <span aria-hidden="true" style={{ position: "absolute", left: 0, right: 0, bottom: h(ceiling), borderTop: "1.5px dashed #1F1F1F" }} />
          {bars.map((b, i) => (
            <div key={i}>
              <div style={{ position: "absolute", left: `${8 + i * slot}%`, bottom: 0, width: `${slot * 0.7}%`, height: h(b.total), background: b.mine ? "#4F46E5" : colors[0], borderRadius: "4px 4px 0 0" }} />
              <span className="mono num" style={{ position: "absolute", left: `${8 + i * slot}%`, width: `${slot * 0.7}%`, bottom: h(b.total) + 5, textAlign: "center", fontSize: 11 }}>{money(b.total, 0)}</span>
            </div>
          ))}
          <div style={{ position: "absolute", left: "72%", bottom: 0, width: "15%", height: h(combined), display: "flex", flexDirection: "column-reverse", borderRadius: "4px 4px 0 0", overflow: "hidden" }}>
            {bars.map((b, i) => <span key={i} style={{ height: h(b.total), background: b.mine ? "#4F46E5" : colors[0], boxShadow: "inset 0 -2px 0 #FFFFFF" }} />)}
          </div>
          <span className="mono num" style={{ position: "absolute", left: "72%", width: "15%", bottom: h(combined) + 6, textAlign: "center", fontSize: 11.5, fontWeight: 500 }}>{money(combined, 0)}</span>
        </div>
        <div className="mono" style={{ position: "relative", height: 32, marginLeft: 56, fontSize: 10.5, color: "var(--muted-2)" }}>
          {bars.map((b, i) => <span key={i} style={{ position: "absolute", left: `${8 + i * slot - slot * 0.15}%`, width: `${slot}%`, textAlign: "center", top: 6 }}>{b.no}<br />{fmtDate(b.date)}</span>)}
          <span style={{ position: "absolute", left: "70%", width: "19%", textAlign: "center", top: 6 }}>combined<br />{days == null ? "same vendor" : days === 0 ? "same day" : `${days} day${days > 1 ? "s" : ""} apart`}</span>
        </div>
        <div className="mono" style={{ display: "flex", flexWrap: "wrap", gap: 14, fontSize: 11, color: "var(--muted-2)", marginTop: 6 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 14, borderTop: "1.5px dashed #1F1F1F" }} />auto-approve ceiling {money(ceiling, 0)}</span>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 12, height: 8, background: "rgba(79,70,229,.15)" }} />just-under band {money(lo, 0)}–{money(ceiling, 0)}</span>
        </div>
      </div>
      {(ev.payment_blocks ?? []).map((p: string) => (
        <div key={p} style={{ display: "flex", gap: 10, alignItems: "center", background: "#EEF0FE", borderRadius: 10, padding: "11px 14px", fontSize: 13.5, color: "#2E2A8A" }}>
          <Lock size={16} strokeWidth={1.8} />
          <span>Payment block requested on <span className="chip" style={{ background: "#FFFFFF" }}>{p}</span> · held for Manager Approval</span>
        </div>
      ))}
    </div>
  );
};

// ---------------------------------------------------------------- R42 price variance, R43 subtotal (EC5)
const R42: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  if (ev.invoice_price == null) return <Generic f={f} result={result} />;
  const tol = 1;
  const inv = result.invoice?.lines.find((l) => l.index === ev.line);
  const width = Math.min(100, (Math.abs(ev.pct) / 25) * 100);
  return (
    <div className="white-box" style={{ overflowX: "auto" }}>
      <table className="tbl">
        <thead><tr><th>SKU</th><th>Line</th><th style={{ textAlign: "right" }}>Invoice</th><th style={{ textAlign: "right" }}>PO</th><th>Difference · tolerance ±{tol}%</th></tr></thead>
        <tbody><tr>
          <td className="mono" style={{ fontSize: 12 }}>{ev.sku}</td>
          <td>{inv?.description ?? `Line ${ev.line}`}</td>
          <td className="num" style={{ textAlign: "right" }}>{money(ev.invoice_price)}</td>
          <td className="num" style={{ textAlign: "right", color: "var(--muted)" }}>{money(ev.po_price)}</td>
          <td style={{ minWidth: 170 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <div style={{ position: "relative", flex: 1, height: 10, background: "#F2F2F0", borderRadius: 999 }}>
                <span aria-hidden="true" style={{ position: "absolute", left: 0, width: "4%", top: -3, bottom: -3, background: "rgba(31,138,91,.25)", borderRadius: 2 }} />
                <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: `${width}%`, background: "#C2410C", borderRadius: 999 }} />
              </div>
              <span className="mono num" style={{ fontSize: 12, color: "#B23A0A", fontWeight: 500, width: 56, textAlign: "right" }}>{ev.pct > 0 ? "+" : ""}{ev.pct.toFixed(1)}%</span>
            </div>
          </td>
        </tr></tbody>
      </table>
      <div className="mono" style={{ padding: "8px 12px", fontSize: 11, color: "var(--muted)", borderTop: "1px solid var(--line-2)" }}>green band = ±{tol}% tolerance · bar scale 0–25%</div>
    </div>
  );
};

const R43: Renderer = ({ f, result }) => {
  const ev = f.evidence;
  if (ev.at_po_prices == null) return <Generic f={f} result={result} />;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", padding: "12px 14px", background: "#FFFFFF", border: "1px solid var(--line)", borderRadius: 10, fontSize: 13.5 }}>
      <span className="num">Subtotal {money(ev.invoice)} vs {money(ev.at_po_prices)} at PO prices</span>
      <span className="num" style={{ fontWeight: 600, color: "#B23A0A" }}>{ev.diff > 0 ? "+" : ""}{money(ev.diff)} ({((ev.diff / ev.at_po_prices) * 100).toFixed(1)}%)</span>
      <span className="mono num" style={{ fontSize: 12, color: "var(--muted)" }}>allowed ±{money(ev.allowed)}</span>
    </div>
  );
};

// ---------------------------------------------------------------- generic key–value
export function Generic({ f }: Props) {
  const entries = Object.entries(f.evidence ?? {});
  if (!entries.length) return <span style={{ fontSize: 13, color: "var(--muted)" }}>No further evidence recorded.</span>;
  const show = (v: any): ReactNode => {
    if (v == null) return "—";
    if (typeof v === "number") return v.toLocaleString("en-US");
    if (typeof v === "string") return v;
    if (Array.isArray(v) && v.every((x) => typeof x !== "object")) return v.join(", ");
    return <span className="mono" style={{ fontSize: 11.5, whiteSpace: "pre-wrap" }}>{JSON.stringify(v, null, 1)}</span>;
  };
  return (
    <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "minmax(110px,170px) minmax(0,1fr)", gap: "8px 14px", fontSize: 13.5, background: "#FFFFFF", border: "1px solid var(--line)", borderRadius: 12, padding: "14px 16px" }}>
      {entries.map(([k, v]) => (
        <div key={k} style={{ display: "contents" }}>
          <dt className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{k}</dt>
          <dd style={{ margin: 0, overflowWrap: "anywhere" }}>{k.includes("last4") && v ? `••••${v}` : show(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

const RENDERERS: Record<string, Renderer> = { R44, R12, R34, R33, R03, R04, R50: Duplicate, R51: Duplicate, R52: Duplicate, R53: Duplicate, R41, R61, R42, R43 };

/** Title shown above the evidence ("Evidence · PO-1001 capacity"). */
export function evidenceTitle(f: Finding): string {
  const ev = f.evidence ?? {};
  switch (f.rule) {
    case "R44": return `Evidence · ${ev.po ?? "PO"} capacity`;
    case "R12": return `Evidence · three readings of ${String(ev.field ?? "the value").replace(/_/g, " ")}`;
    case "R34": return "Evidence · characters in the vendor name";
    case "R33": return "Evidence · identity check";
    case "R03": return "Evidence · text under a white box";
    case "R04": return "Evidence · hidden text";
    case "R41": return "Evidence · PO candidates";
    case "R61": return "Evidence · bills from this vendor within 7 days";
    case "R42": return "Evidence · price vs PO";
    case "R43": return "Evidence · subtotal at PO prices";
    case "R50": case "R51": case "R52": case "R53": return "Evidence · compared with an earlier invoice";
  }
  return "Evidence";
}

export function Evidence({ f, result }: Props) {
  const R = RENDERERS[f.rule];
  // INFO notes with tiny evidence read better as key–value.
  if (!R || (f.severity === "INFO" && f.rule !== "R12")) return <Generic f={f} result={result} />;
  return <R f={f} result={result} />;
}
