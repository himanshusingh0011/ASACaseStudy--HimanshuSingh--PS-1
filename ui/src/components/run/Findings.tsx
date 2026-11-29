import { useState } from "react";
import type { Finding, RunResult } from "../../api/types";
import { useApp } from "../../lib/app-state";
import { QUEUE, SEV_ORDER, SEV_STYLE } from "../../lib/format";
import { Evidence, evidenceTitle } from "./evidence";

/** Which highlight keys on the document a finding points at. */
export function findingKeys(f: Finding, idx: number): string[] {
  const ev = f.evidence ?? {};
  switch (f.rule) {
    case "R44": return (ev.lines ?? []).filter((l: any) => l.excess_qty).map((l: any) => `l:${l.line}`);
    case "R12": return [`f:${ev.field}`];
    case "R30": case "R32": case "R33": case "R34": return ["f:vendor_name", "f:vendor_tax_id", "f:bank_account"];
    case "R31": return ["f:bank_account"];
    case "R03": case "R04": return [`x:${f.rule}:${idx}`];
    case "R50": case "R51": case "R52": case "R53": return ["f:invoice_number", "f:delivery_reference", "f:total"];
    case "R40": case "R41": case "R25": return ["f:po_reference"];
    case "R42": return [`l:${ev.line}`];
    case "R43": case "R20": return ["f:subtotal"];
    case "R60": case "R61": return ["f:total"];
    case "R22": return ["f:subtotal", "f:tax_amount", "f:total"];
    case "R23": return ["f:tax_amount", "f:tax_rate"];
    case "R24": return ["f:invoice_date", "f:due_date"];
    case "R26": return ["f:bill_to_name"];
    case "R10": case "R11": return (ev.missing ?? ev.fields ?? []).map((x: string) => `f:${x}`);
  }
  return [];
}

export function FindingCard({ f, idx, result, onHover, delay }: { f: Finding; idx: number; result: RunResult; onHover: (keys: string[]) => void; delay?: number }) {
  const { rules } = useApp();
  const [raw, setRaw] = useState(false);
  const [open, setOpen] = useState(f.severity !== "INFO");
  const keys = findingKeys(f, idx);
  return (
    <article className="card slide-in" onMouseEnter={() => onHover(keys)} onMouseLeave={() => onHover([])} onFocus={() => onHover(keys)}
      style={{ padding: "18px 18px 16px", display: "flex", flexDirection: "column", gap: 12, animationDelay: `${delay ?? 0}ms` }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
        <span className="sev" style={{ ...SEV_STYLE[f.severity], fontWeight: 500 }} title={f.severity}>{f.rule}</span>
        <h3 style={{ margin: 0, fontSize: 15, fontWeight: 500, letterSpacing: "-0.01em" }}>{rules[f.rule]?.title ?? f.rule}</h3>
        <span style={{ flex: 1 }} />
        <span className="mono" style={{ fontSize: 11, color: "var(--muted)", border: "1px solid var(--line)", borderRadius: 6, padding: "0 6px", lineHeight: "18px" }}>{f.stage}</span>
        {f.queue && <span className="mono" style={{ fontSize: 11, color: QUEUE[f.queue]?.deep }}>→ {QUEUE[f.queue]?.label ?? f.queue}</span>}
      </div>
      <p style={{ margin: 0, fontSize: 14, lineHeight: 1.55, color: "var(--ink-2)" }}>{f.message}</p>
      {Object.keys(f.evidence ?? {}).length > 0 && (
        open ? (
          <div className="ev-box">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <span className="eyebrow">{evidenceTitle(f)}</span>
              <span style={{ display: "flex", gap: 6 }}>
                <button type="button" onClick={() => setRaw(!raw)} aria-pressed={raw} style={{ background: "#FFFFFF", border: "1px solid #E2E2E2", borderRadius: 999, fontSize: 12, padding: "3px 10px", cursor: "pointer", color: "var(--muted-2)" }}>{raw ? "Hide raw" : "View raw"}</button>
                {f.severity === "INFO" && <button type="button" onClick={() => setOpen(false)} style={{ background: "none", border: 0, fontSize: 12, cursor: "pointer", color: "var(--muted)" }}>Collapse</button>}
              </span>
            </div>
            {raw
              ? <pre className="mono" style={{ margin: 0, fontSize: 11.5, lineHeight: 1.55, color: "#E9E9E6", background: "#18181A", borderRadius: 10, padding: "12px 14px", whiteSpace: "pre-wrap", maxHeight: 320, overflow: "auto" }}>{JSON.stringify(f.evidence, null, 2)}</pre>
              : <Evidence f={f} result={result} />}
          </div>
        ) : (
          <button type="button" onClick={() => setOpen(true)} style={{ alignSelf: "flex-start", background: "none", border: 0, padding: 0, fontSize: 12.5, color: "var(--muted-2)", cursor: "pointer", textDecoration: "underline" }}>Show evidence</button>
        )
      )}
    </article>
  );
}

export function FindingsList({ result, onHover, animate }: { result: RunResult; onHover: (k: string[]) => void; animate: boolean }) {
  const all = result.stages.flatMap((s) => s.findings);
  const idxOf = (f: Finding) => all.indexOf(f);
  if (!all.length) {
    return (
      <div className="card" style={{ padding: "40px 24px", textAlign: "center", background: "var(--panel)", display: "flex", flexDirection: "column", gap: 8, alignItems: "center" }}>
        <span style={{ fontSize: 17, fontWeight: 500, letterSpacing: "-0.02em" }}>No findings</span>
        <span style={{ fontSize: 13.5, color: "var(--muted)" }}>Every value was found on the page and every check passed.</span>
      </div>
    );
  }
  let n = 0;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {SEV_ORDER.map((sev) => {
        const list = all.filter((f) => f.severity === sev);
        if (!list.length) return null;
        return (
          <div key={sev} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="sev" style={SEV_STYLE[sev]}>{sev}</span>
              <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>{list.length} finding{list.length > 1 ? "s" : ""}{sev === "INFO" ? " · notes, no effect on the decision" : ""}</span>
            </div>
            {list.map((f) => <FindingCard key={idxOf(f)} f={f} idx={idxOf(f)} result={result} onHover={onHover} delay={animate ? 120 * n++ : 0} />)}
          </div>
        );
      })}
    </div>
  );
}
