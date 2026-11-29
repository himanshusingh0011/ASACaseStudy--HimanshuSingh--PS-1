import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CornerDownLeft, Search, X } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../lib/app-state";
import { decisionPill, money } from "../lib/format";
import { SCENARIO_TESTS, expectedLabel } from "../lib/scenarios";

/** Ctrl+K: search the 25 bundled test invoices and run one. */
export function Picker() {
  const { pickerOpen, setPickerOpen, samples, replay } = useApp();
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => { if (pickerOpen) { setQ(""); setSel(0); } }, [pickerOpen]);

  const list = useMemo(() => {
    const t = q.trim().toLowerCase();
    return samples.filter((s) => !t || `${s.scenario} ${s.file} ${s.title} ${SCENARIO_TESTS[s.scenario ?? ""] ?? ""}`.toLowerCase().includes(t));
  }, [samples, q]);

  if (!pickerOpen) return null;

  const run = async (file: string) => {
    setBusy(true);
    try {
      const r = await api.runSample(file, replay ? "replay" : null);
      setPickerOpen(false);
      navigate(`/runs/${r.run_id}`);
    } finally { setBusy(false); }
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") setPickerOpen(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); setSel((i) => Math.min(list.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setSel((i) => Math.max(0, i - 1)); }
    else if (e.key === "Enter" && list[sel]) { e.preventDefault(); void run(list[sel].file); }
  };

  return (
    <div role="presentation" onClick={() => setPickerOpen(false)}
      style={{ position: "fixed", inset: 0, background: "rgba(20,20,22,.28)", backdropFilter: "blur(2px)", zIndex: 50, display: "flex", justifyContent: "center", alignItems: "flex-start", paddingTop: "10vh" }}>
      <div role="dialog" aria-modal="true" aria-label="Choose a test invoice" onClick={(e) => e.stopPropagation()} onKeyDown={onKey}
        className="card" style={{ width: 680, maxWidth: "calc(100vw - 32px)", maxHeight: "72vh", display: "flex", flexDirection: "column", overflow: "hidden", boxShadow: "0 24px 60px rgba(0,0,0,.18)", animation: "tickIn .2s ease-out both" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "14px 16px", borderBottom: "1px solid var(--line)" }}>
          <Search size={18} strokeWidth={1.5} color="#6B6B6B" />
          <input ref={input} autoFocus value={q} onChange={(e) => { setQ(e.target.value); setSel(0); }} placeholder="Search test invoices: EC6, duplicate, scan…" aria-label="Search test invoices"
            style={{ border: 0, outline: "none", flex: 1, font: "inherit", fontSize: 16 }} />
          {replay && <span className="mono pill" style={{ color: "#525252", background: "#F1F1EF" }}>replay</span>}
          <button type="button" aria-label="Close" onClick={() => setPickerOpen(false)} style={{ background: "none", border: 0, cursor: "pointer", color: "#6B6B6B", display: "flex" }}><X size={18} /></button>
        </div>
        <ul role="listbox" aria-label="Test invoices" style={{ listStyle: "none", margin: 0, padding: 6, overflow: "auto" }}>
          {list.map((s, i) => (
            <li key={s.file} role="option" aria-selected={i === sel}>
              <button type="button" disabled={busy} onMouseEnter={() => setSel(i)} onClick={() => run(s.file)}
                style={{ width: "100%", display: "flex", alignItems: "center", gap: 12, padding: "10px 12px", border: 0, borderRadius: 10, background: i === sel ? "#F4F4F2" : "transparent", cursor: "pointer", textAlign: "left" }}>
                <span className="mono" style={{ width: 46, fontSize: 12.5, fontWeight: 500 }}>{s.scenario}</span>
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                  <span style={{ fontSize: 13.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{SCENARIO_TESTS[s.scenario ?? ""] ?? s.title}</span>
                  <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.file}</span>
                </span>
                <span className="mono" style={{ fontSize: 10.5, letterSpacing: ".05em", color: "var(--muted-2)", border: "1px solid #E2E2E2", borderRadius: 6, padding: "0 6px", lineHeight: "18px" }}>{s.scanned ? "SCAN" : "TYPED"}</span>
                {s.expected && <span className="pill" style={decisionPill(s.expected.decision)} title={`expected ${money(s.expected.approved_amount)}`}>{expectedLabel(s)}</span>}
                {i === sel && <CornerDownLeft size={14} color="#6B6B6B" />}
              </button>
            </li>
          ))}
          {!list.length && <li style={{ padding: 24, textAlign: "center", color: "var(--muted)", fontSize: 13.5 }}>No test invoice matches “{q}”.</li>}
        </ul>
        <div className="mono" style={{ borderTop: "1px solid var(--line)", padding: "8px 14px", fontSize: 11, color: "var(--muted)", display: "flex", gap: 14 }}>
          <span>↑↓ choose</span><span>Enter run</span><span>Esc close</span>
        </div>
      </div>
    </div>
  );
}
