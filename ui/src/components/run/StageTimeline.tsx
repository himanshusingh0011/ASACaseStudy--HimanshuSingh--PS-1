import { useState } from "react";
import { Check, Minus, X } from "lucide-react";
import type { Stage } from "../../api/types";
import { DOT, SEV_STYLE, SEV_ORDER } from "../../lib/format";
import { stageFacts, stageLine } from "./stageSummary";

export function StageTimeline({ stages, live }: { stages: Stage[]; live: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const done = stages.filter((s) => !["pending", "running"].includes(s.status)).length;
  const total = stages.reduce((n, s) => n + (s.duration_ms || 0), 0);
  const running = stages.some((s) => s.status === "running") || (done > 0 && done < stages.length);
  const fill = done / stages.length;

  return (
    <section aria-label="Pipeline" className="card col-pipeline" style={{ padding: "16px 14px 10px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", padding: "0 4px 10px" }}>
        <span className="eyebrow">Pipeline</span>
        <span className="mono num" style={{ fontSize: 12, color: "var(--muted)" }} aria-live="polite">
          {done}/{stages.length} · {running ? "running" : `${total.toLocaleString()} ms`}
        </span>
      </div>
      <div style={{ position: "relative" }}>
        <div aria-hidden="true" style={{ position: "absolute", left: 14, top: 20, bottom: 24, width: 2, background: "var(--line)", borderRadius: 2 }} />
        <div aria-hidden="true" style={{ position: "absolute", left: 14, top: 20, bottom: 24, width: 2, background: "#1F8A5B", borderRadius: 2, transformOrigin: "top", transform: `scaleY(${fill})`, transition: "transform .45s ease-out" }} />
        <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column" }}>
          {stages.map((s, i) => {
            const worst = SEV_ORDER.find((sev) => s.findings.some((f) => f.severity === sev));
            const n = s.findings.length;
            const isOpen = open === s.key;
            const pendingLike = s.status === "pending";
            return (
              <li key={s.key} style={!live && s.status !== "pending" ? { animation: "tickIn .45s ease-out both", animationDelay: `${i * 40}ms` } : undefined}>
                <button type="button" onClick={() => setOpen(isOpen ? null : s.key)} aria-expanded={isOpen} disabled={pendingLike}
                  style={{ display: "flex", gap: 12, width: "100%", background: "none", border: 0, padding: "8px 4px", textAlign: "left", cursor: pendingLike ? "default" : "pointer", borderRadius: 10, opacity: pendingLike ? 0.55 : 1 }}>
                  <span style={{ position: "relative", zIndex: 1, flex: "0 0 22px", height: 22, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 0 0 4px #FFFFFF", ...DOT[s.status] }}>
                    {s.status === "passed" && <Check size={12} strokeWidth={3} color="#FFFFFF" />}
                    {(s.status === "warning" || s.status === "failed" || s.status === "error") && (s.status === "failed" && worst === "REJECT"
                      ? <X size={12} strokeWidth={3} color="#FFFFFF" />
                      : <span style={{ color: "#FFFFFF", fontWeight: 700, fontSize: 12, lineHeight: 1 }}>!</span>)}
                    {s.status === "skipped" && <Minus size={11} strokeWidth={2.5} color="#9A9A9A" />}
                    <span className="sr">{s.status}</span>
                  </span>
                  <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                    <span style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
                      <span className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>{s.key}</span>
                      <span style={{ fontSize: 14, fontWeight: 500 }}>{s.name}</span>
                      {n > 0 && worst && <span className="mono" style={{ fontSize: 10.5, padding: "0 6px", borderRadius: 999, lineHeight: "17px", ...SEV_STYLE[worst] }}>{n}</span>}
                      <span style={{ flex: 1 }} />
                      <span className="mono num" style={{ fontSize: 11.5, color: "var(--muted)" }}>
                        {s.status === "running" ? "…" : s.status === "pending" ? "" : `${s.duration_ms} ms`}
                      </span>
                    </span>
                    <span style={{ fontSize: 12.5, color: "var(--muted)", lineHeight: 1.4, overflowWrap: "anywhere" }}>{stageLine(s)}</span>
                  </span>
                </button>
                {isOpen && (
                  <div style={{ margin: "0 0 8px 38px", padding: "10px 12px", background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 10, display: "flex", flexDirection: "column", gap: 6, fontSize: 12.5 }}>
                    {stageFacts(s).map(([k, v], j) => (
                      <span key={j} style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                        <span style={{ color: "var(--muted)", flex: "0 0 auto" }}>{k}</span>
                        <span className="mono" style={{ fontSize: 11.5, textAlign: "right", overflowWrap: "anywhere" }}>{v}</span>
                      </span>
                    ))}
                    {s.findings.map((f, j) => (
                      <span key={j} style={{ display: "flex", gap: 6, alignItems: "baseline", paddingTop: 4, borderTop: "1px solid var(--line)" }}>
                        <span className="sev" style={SEV_STYLE[f.severity]}>{f.rule}</span>
                        <span style={{ lineHeight: 1.4 }}>{f.message}</span>
                      </span>
                    ))}
                    {!s.findings.length && !stageFacts(s).length && <span style={{ color: "var(--muted)" }}>Nothing to report.</span>}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
