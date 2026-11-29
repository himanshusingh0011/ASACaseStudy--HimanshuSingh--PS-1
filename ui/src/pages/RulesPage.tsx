import { useApp } from "../lib/app-state";
import { QUEUE, QUEUE_ORDER, SEV_STYLE, money } from "../lib/format";

const OVERBILLING: [string, string][] = [
  ["partial", "approve what fits the PO, hold the excess"],
  ["hold_all", "hold the whole invoice"],
  ["reject_and_request_new_invoice", "reject; ask for a corrected invoice"],
];
const INFERENCE: [string, string][] = [
  ["auto", "infer a missing PO when one candidate clearly wins"],
  ["strict", "no PO number on the invoice means hold"],
];

function Options({ current, options }: { current?: string; options: [string, string][] }) {
  return (
    <ul style={{ margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5, color: "var(--muted-2)", lineHeight: 1.45 }}>
      {options.map(([k, d]) => (
        <li key={k}>{k === current ? <b className="mono" style={{ fontWeight: 500, color: "var(--ink)" }}>{k}</b> : <span className="mono">{k}</span>} · {d}</li>
      ))}
    </ul>
  );
}

export function RulesPage() {
  const { rules, config } = useApp();
  const p = config?.policies;
  const stages = config?.stages ?? {};
  const groups = Object.entries(stages).map(([k, name]) => ({ k, name, rules: Object.entries(rules).filter(([, r]) => r.stage === k) })).filter((g) => g.rules.length);
  const box = { background: "rgba(255,255,255,.85)", borderRadius: 12, padding: "14px 16px", display: "flex", flexDirection: "column" as const, gap: 4 };

  return (
    <main className="page" style={{ gap: 24 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 8, maxWidth: 760 }}>
        <span className="eyebrow">Rules &amp; policies</span>
        <h1 className="h1">How it decides</h1>
      </div>

      <section aria-label="How it decides" style={{ position: "relative", overflow: "hidden", borderRadius: 18, border: "1px solid var(--line)", padding: 24, background: "radial-gradient(70% 120% at 0% 0%,#D9D3F0 0%,rgba(217,211,240,0) 60%),radial-gradient(60% 120% at 100% 100%,#F3C4CF 0%,rgba(243,196,207,0) 65%),#F7F5FA" }}>
        <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 22 }}>
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "stretch", gap: 10 }}>
            {[["1 · Read", "The AI extracts fields", "S3 · nothing else"], ["2 · Ground", "Every value found on the page", "text layer, OCR, arithmetic"], ["3 · Check", "Named rules R01–R61 fire", "deterministic, versioned"]].map(([e, t, s]) => (
              <div key={e} style={{ display: "contents" }}>
                <div style={{ ...box, flex: "1 1 180px" }}><span className="eyebrow">{e}</span><span style={{ fontSize: 15, fontWeight: 500 }}>{t}</span><span style={{ fontSize: 12.5, color: "var(--muted-2)" }}>{s}</span></div>
                <span aria-hidden="true" style={{ alignSelf: "center", color: "var(--muted-2)" }}>→</span>
              </div>
            ))}
            <div style={{ ...box, flex: "1 1 180px", background: "#111111", color: "#FFFFFF" }}><span className="eyebrow" style={{ color: "#BDBDBD" }}>4 · Decide</span><span style={{ fontSize: 15, fontWeight: 500 }}>Worst severity wins</span><span style={{ fontSize: 12.5, color: "#D4D4D4" }}>owner = highest-priority queue</span></div>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(340px,1fr))", gap: 12 }}>
            <div style={{ ...box, gap: 10 }}><span className="eyebrow">Decision precedence</span>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, fontSize: 13 }}>
                <span className="sev" style={{ ...SEV_STYLE.REJECT, fontSize: 12 }}>REJECT</span><span aria-hidden="true">&gt;</span>
                <span className="sev" style={{ ...SEV_STYLE.HOLD, fontSize: 12 }}>HOLD</span><span aria-hidden="true">&gt;</span>
                <span className="sev" style={{ ...SEV_STYLE.PARTIAL, fontSize: 12 }}>PARTIAL</span><span aria-hidden="true">&gt;</span>
                <span className="sev" style={{ color: "#177A4F", background: "#E8F5EE", fontSize: 12 }}>APPROVE</span>
              </div>
            </div>
            <div style={{ ...box, gap: 10 }}><span className="eyebrow">Queue priority</span>
              <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 6, fontSize: 12.5 }}>
                {QUEUE_ORDER.map((q, i) => (
                  <span key={q} style={{ display: "contents" }}>
                    {i > 0 && <span aria-hidden="true">&gt;</span>}
                    <span style={{ color: QUEUE[q].deep, background: QUEUE[q].bg, borderRadius: 999, padding: "0 9px", lineHeight: "22px" }}>{QUEUE[q].label}</span>
                  </span>
                ))}
              </div>
            </div>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 28, fontSize: 20, fontWeight: 500, letterSpacing: "-0.025em" }}>
            <span>The AI reads; rules decide.</span><span style={{ color: "#4E4A5E" }}>Can’t read it confidently → can’t approve it.</span>
          </div>
        </div>
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 8 }}>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 500, letterSpacing: "-0.02em" }}>Current policies</h2>
          <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>Changed in config/rules.yaml; every run records the rules version.</span>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(250px,1fr))", gap: 12 }}>
          <div className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 10 }}><span className="eyebrow">Over-billing</span><span className="mono" style={{ fontSize: 15, fontWeight: 500 }}>{p?.overbilling}</span><Options current={p?.overbilling} options={OVERBILLING} /></div>
          <div className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 10 }}><span className="eyebrow">PO inference</span><span className="mono" style={{ fontSize: 15, fontWeight: 500 }}>{p?.po_inference}</span><Options current={p?.po_inference} options={INFERENCE} /></div>
          <div className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 10 }}><span className="eyebrow">Auto-approve ceiling</span><span className="num" style={{ fontSize: 26, fontWeight: 500, letterSpacing: "-0.02em" }}>{p ? money(p.auto_approve_ceiling, 0) : "—"}</span><span style={{ fontSize: 12.5, color: "var(--muted-2)", lineHeight: 1.45 }}>Above this, or across split bills within 7 days, a manager approves.</span></div>
          <div className="card" style={{ padding: "16px 18px", display: "flex", flexDirection: "column", gap: 10 }}><span className="eyebrow">Price tolerance</span><span className="num" style={{ fontSize: 26, fontWeight: 500, letterSpacing: "-0.02em" }}>±{p ? +(p.price_tolerance * 100).toFixed(2) : "—"}%</span><span style={{ fontSize: 12.5, color: "var(--muted-2)", lineHeight: 1.45 }}>Unit price vs PO price, per line.</span></div>
        </div>
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 500, letterSpacing: "-0.02em" }}>Rules catalogue</h2>
          <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>rules {config?.rules_version}</span>
        </div>
        <div className="card" style={{ overflow: "hidden" }}>
          {groups.map((g, gi) => (
            <div key={g.k} style={{ display: "flex", flexWrap: "wrap", borderTop: gi ? "1px solid var(--line)" : 0 }}>
              <div style={{ flex: "0 0 170px", padding: "14px 18px", background: "var(--panel)", display: "flex", flexDirection: "column", gap: 2 }}>
                <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{g.k}</span>
                <span style={{ fontSize: 14.5, fontWeight: 500 }}>{g.name}</span>
              </div>
              <div style={{ flex: "1 1 560px", minWidth: 0 }}>
                {g.rules.map(([code, r], i) => (
                  <div key={code} style={{ display: "grid", gridTemplateColumns: "52px minmax(0,1fr) 84px minmax(0,280px)", gap: 12, alignItems: "center", padding: "10px 18px", borderTop: i ? "1px solid #F4F4F2" : 0, fontSize: 13.5 }}>
                    <span className="mono" style={{ fontSize: 12.5, fontWeight: 500 }}>{code}</span>
                    <span>{r.title}</span>
                    <span>{r.fails && <span className="sev" style={SEV_STYLE[r.fails]}>{r.fails}</span>}</span>
                    <span style={{ fontSize: 12.5, color: "var(--muted-2)" }}>{r.then}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
