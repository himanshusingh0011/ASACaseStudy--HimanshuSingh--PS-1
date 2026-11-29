import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Lock, Pause, X } from "lucide-react";
import type { Decision, RunResult } from "../../api/types";
import { DECISION, QUEUE, money } from "../../lib/format";

/** Count a number up from 0 when it first appears (respects reduced motion). */
export function useCountUp(target: number, run: boolean, ms = 900) {
  const [v, setV] = useState(run ? 0 : target);
  useEffect(() => {
    if (!run || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setV(target); return; }
    let raf = 0;
    const t0 = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / ms);
      setV(target * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, run, ms]);
  return v;
}

export function DecisionIcon({ d, size = 30 }: { d: Decision; size?: number }) {
  const s = DECISION[d];
  if (d === "PARTIALLY_APPROVED") {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="9" fill="none" stroke={s.deep} strokeWidth="1.6" />
        <path d="M12 3a9 9 0 0 1 0 18z" fill={s.color} />
      </svg>
    );
  }
  const Icon = d === "APPROVED" ? Check : d === "REJECTED" ? X : Pause;
  return (
    <span style={{ width: size, height: size, borderRadius: "50%", background: s.color, display: "inline-flex", alignItems: "center", justifyContent: "center", flex: `0 0 ${size}px` }}>
      <Icon size={size * 0.55} strokeWidth={2.4} color="#FFFFFF" />
    </span>
  );
}

/** Turn invoice / PO numbers inside a sentence into chips. */
export function withChips(text: string, tokens: (string | null | undefined)[], link?: (t: string) => string | null): ReactNode[] {
  const list = [...new Set(tokens.filter((t): t is string => !!t && t.length > 2))].sort((a, b) => b.length - a.length);
  if (!list.length) return [text];
  const re = new RegExp(`(${list.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
  return text.split(re).map((part, i) => {
    if (!list.includes(part)) return part;
    const to = link?.(part);
    return to
      ? <Link key={i} to={to} className="chip" style={{ background: "rgba(255,255,255,.7)" }}>{part}</Link>
      : <span key={i} className="chip" style={{ background: "rgba(255,255,255,.7)" }}>{part}</span>;
  });
}

export function DecisionCard({ result, animate }: { result: RunResult; animate: boolean }) {
  const d = result.decision;
  const s = DECISION[d.decision];
  const total = d.invoice_total ?? 0;
  const approved = useCountUp(d.approved_amount ?? 0, animate);
  const held = useCountUp(d.held_amount ?? 0, animate);
  const tot = useCountUp(total, animate);
  const aShare = total > 0 ? (d.approved_amount / total) * 100 : 0;
  const hShare = total > 0 ? (d.held_amount / total) * 100 : 0;
  const [bar, setBar] = useState(animate ? 0 : 1);
  useEffect(() => { if (animate) { const t = setTimeout(() => setBar(1), 80); return () => clearTimeout(t); } }, [animate]);
  const invNo = result.invoice?.fields?.invoice_number?.value as string | undefined;
  const fired = d.rules_fired.length ? d.rules_fired.join(" · ") : "no rules fired";
  const policy = result.stages.find((x) => x.key === "S9")?.summary?.overbilling_policy;
  const block = d.side_effects.filter((e) => e.payment_block);
  const deepText = "#5C5148";

  return (
    <section aria-label="Decision" className={animate ? "tick-in" : undefined}
      style={{ position: "relative", overflow: "hidden", borderRadius: 16, border: `1px solid ${s.border}`, padding: "22px 24px 20px", background: s.gradient }}>
      <svg aria-hidden="true" width="100%" height="100%" className="grain">
        <filter id="grainD"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch" /><feColorMatrix values="0 0 0 0 .5  0 0 0 0 .4  0 0 0 0 .3  0 0 0 .5 0" /></filter>
        <rect width="100%" height="100%" filter="url(#grainD)" />
      </svg>
      <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className="eyebrow" style={{ color: deepText }}>Decision · S10</span>
          <span className="mono" style={{ fontSize: 11.5, color: deepText }}>{fired}{d.rules_fired.includes("R44") && policy ? ` · policy ${policy}` : ""}</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <DecisionIcon d={d.decision} />
          <span style={{ fontSize: 30, fontWeight: 500, letterSpacing: "-0.03em", color: s.deep }}>{s.label}</span>
        </div>
        <p style={{ margin: 0, fontSize: 15.5, lineHeight: 1.6, color: "var(--ink-2)", maxWidth: 680 }}>
          {withChips(d.headline, [invNo, d.po_number, ...block.map((b) => b.payment_block)], (t) => (t === d.po_number ? "/reference" : null))}
        </p>
        {total > 0 && (
          <>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3,minmax(0,1fr))", gap: 12, paddingTop: 4 }}>
              <Figure label="Approved" value={money(approved)} color="#145F3E" dim={d.approved_amount === 0} />
              <Figure label="Held" value={money(held)} color={d.decision === "REJECTED" ? s.deep : "#6E4508"} dim={d.held_amount === 0} />
              <Figure label="Invoice total" value={money(tot)} color="#4A4A4A" weight={400} />
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div role="img" aria-label={`${aShare.toFixed(0)} percent approved, ${hShare.toFixed(0)} percent held`}
                style={{ display: "flex", height: 10, borderRadius: 999, overflow: "hidden", background: "rgba(255,255,255,.6)" }}>
                <span style={{ width: `${aShare * bar}%`, background: "#1F8A5B", transition: "width .9s cubic-bezier(.2,.7,.2,1)" }} />
                <span style={{ width: `${hShare * bar}%`, background: d.decision === "REJECTED" ? "repeating-linear-gradient(135deg,#C2410C 0 4px,#E3896A 4px 7px)" : d.decision === "ON_HOLD" ? "repeating-linear-gradient(135deg,#4F46E5 0 4px,#8B85F0 4px 7px)" : "repeating-linear-gradient(135deg,#B7791F 0 4px,#D9A452 4px 7px)", transition: "width .9s cubic-bezier(.2,.7,.2,1)" }} />
              </div>
              <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, color: deepText }}>
                <span>{aShare.toFixed(0)}% approved{d.po_number ? ` · ${d.po_inferred ? "inferred " : ""}${d.po_number}` : ""}</span>
                <span>{d.decision === "REJECTED" ? "not payable" : `${hShare.toFixed(0)}% held`}</span>
              </div>
            </div>
          </>
        )}
        {(d.owner_queue || d.other_queues.length > 0) && (
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
            <span className="eyebrow" style={{ color: deepText }}>Owner</span>
            {d.owner_queue && (
              <Link to="/queues" style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 500, color: QUEUE[d.owner_queue].deep, background: QUEUE[d.owner_queue].bg, borderRadius: 999, padding: "0 10px", lineHeight: "26px", textDecoration: "none" }}>
                <span aria-hidden="true" style={{ width: 6, height: 6, borderRadius: "50%", background: QUEUE[d.owner_queue].color }} />{QUEUE[d.owner_queue].label}
              </Link>
            )}
            {d.other_queues.map((q) => (
              <span key={q} style={{ fontSize: 12, color: "#4A4A4A", background: "rgba(255,255,255,.6)", borderRadius: 999, padding: "0 9px", lineHeight: "22px" }}>also {QUEUE[q]?.label ?? q}</span>
            ))}
          </div>
        )}
        <div style={{ display: "flex", gap: 12, alignItems: "flex-start", background: "rgba(255,255,255,.82)", border: "1px solid rgba(255,255,255,.9)", borderRadius: 12, padding: "14px 16px" }}>
          <span style={{ flex: "0 0 28px", height: 28, borderRadius: "50%", background: "#111111", color: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center" }}><ArrowRight size={15} strokeWidth={2} /></span>
          <span style={{ display: "flex", flexDirection: "column", gap: 3 }}>
            <span className="eyebrow">Next action</span>
            <span style={{ fontSize: 14.5, lineHeight: 1.5 }}>{d.next_action}</span>
          </span>
        </div>
        {block.map((b, i) => (
          <div key={i} style={{ display: "flex", gap: 10, alignItems: "center", background: "#EEF0FE", borderRadius: 10, padding: "11px 14px", fontSize: 13.5, color: "#2E2A8A" }}>
            <Lock size={16} strokeWidth={1.8} />
            <span>Payment block placed on <span className="chip" style={{ background: "#FFFFFF" }}>{b.payment_block}</span>{b.reason ? ` (${b.reason})` : ""}. It stays blocked until a manager decides.</span>
          </div>
        ))}
      </div>
    </section>
  );
}

function Figure({ label, value, color, dim, weight = 500 }: { label: string; value: string; color: string; dim?: boolean; weight?: number }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
      <span className="eyebrow" style={{ color: "#5C5148" }}>{label}</span>
      <span className="num" style={{ fontSize: 30, fontWeight: weight, letterSpacing: "-0.02em", color, opacity: dim ? 0.45 : 1, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{value}</span>
    </div>
  );
}

export function DecisionSkeleton() {
  return (
    <section aria-label="Decision pending" style={{ borderRadius: 16, border: "1px solid var(--line)", padding: "22px 24px 20px", background: "var(--panel)", display: "flex", flexDirection: "column", gap: 16 }}>
      <span className="eyebrow">Decision · waiting for S10</span>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}><span style={{ width: 30, height: 30, borderRadius: "50%", background: "#E6E6E3" }} /><span className="skeleton" style={{ width: 240, height: 26 }} /></div>
      <span className="skeleton" style={{ width: "88%", height: 14 }} />
      <span className="skeleton" style={{ width: "62%", height: 14 }} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 12 }}>
        {[0, 1, 2].map((i) => <span key={i} className="skeleton" style={{ height: 40 }} />)}
      </div>
      <span className="skeleton" style={{ height: 54, borderRadius: 12 }} />
    </section>
  );
}
