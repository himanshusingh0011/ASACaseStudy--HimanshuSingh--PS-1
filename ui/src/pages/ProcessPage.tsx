import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, Layers, Upload } from "lucide-react";
import { api } from "../api/client";
import { useApp, useFetch } from "../lib/app-state";
import { decisionPill, DECISION, money } from "../lib/format";

// Fallback until /api/config arrives; the real limit is ingest.max_upload_mb in config/rules.yaml.
const DEFAULT_MAX_MB = 10;

export function ReplaySwitch() {
  const { replay, setReplay } = useApp();
  return (
    <button type="button" role="switch" aria-checked={replay} onClick={() => setReplay(!replay)}
      style={{ display: "flex", alignItems: "center", gap: 12, background: "none", border: 0, cursor: "pointer", padding: 4, textAlign: "left" }}>
      <span aria-hidden="true" style={{ width: 36, height: 20, borderRadius: 999, background: replay ? "#111111" : "#D9D9D6", position: "relative", flex: "0 0 36px", transition: "background .2s" }}>
        <span style={{ position: "absolute", top: 2, left: replay ? 18 : 2, width: 16, height: 16, borderRadius: "50%", background: "#FFFFFF", boxShadow: "0 1px 2px rgba(0,0,0,.2)", transition: "left .2s" }} />
      </span>
      <span style={{ display: "flex", flexDirection: "column" }}>
        <span style={{ fontSize: 14, fontWeight: 500 }}>Use offline answers (replay)</span>
        <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Sends <span className="mono">?mode=replay</span>. Needed to show EC7’s simulated misread.</span>
      </span>
    </button>
  );
}

export function ProcessPage() {
  const { replay, setPickerOpen, config } = useApp();
  const MAX_MB = config?.policies.max_upload_mb ?? DEFAULT_MAX_MB;
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const recent = useFetch(() => api.runs(6), []);

  const send = async (file: File | undefined) => {
    setErr(null);
    if (!file) return;
    if (!file.size) return setErr("That file is empty.");
    if (file.size > MAX_MB * 1024 * 1024) return setErr(`That file is larger than ${MAX_MB} MB. One invoice per file, please.`);
    if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") return setErr("Only PDF invoices are accepted. Typed or scanned PDFs both work.");
    setBusy(true);
    try {
      const r = await api.upload(file, replay ? "replay" : null);
      navigate(`/runs/${r.run_id}`);
    } catch (e: any) {
      setErr(e.message ?? "Upload failed.");
    } finally { setBusy(false); }
  };

  const rows = (recent.data ?? []).filter((r) => r.status === "finished").slice(0, 5);

  return (
    <main style={{ padding: "40px 32px 56px", display: "flex", justifyContent: "center" }}>
      <div style={{ width: "100%", maxWidth: 1040, display: "flex", flexDirection: "column", gap: 28 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <span className="eyebrow">Process invoice</span>
          <h1 style={{ margin: 0, fontSize: 42, fontWeight: 500, letterSpacing: "-0.035em", lineHeight: 1.05 }}>The AI reads. Rules decide.</h1>
          <p className="lead" style={{ maxWidth: 620, fontSize: 15.5 }}>Upload a vendor invoice. The agent reads it, checks every value against the page and Halden’s records in 11 steps, and tells you what to do next.</p>
        </div>

        <section aria-label="Upload" style={{ position: "relative", overflow: "hidden", borderRadius: 22, padding: 14, background: "radial-gradient(70% 90% at 0% 0%,#BFD8F2 0%,rgba(191,216,242,0) 70%),radial-gradient(60% 90% at 100% 100%,#F2A38F 0%,rgba(242,163,143,0) 70%),linear-gradient(120deg,#DCE8F4 0%,#F6D3B8 60%,#F4BBA6 100%)" }}>
          <svg aria-hidden="true" width="100%" height="100%" className="grain"><filter id="grainE"><feTurbulence type="fractalNoise" baseFrequency=".8" numOctaves="2" stitchTiles="stitch" /><feColorMatrix values="0 0 0 0 .45  0 0 0 0 .4  0 0 0 0 .4  0 0 0 .5 0" /></filter><rect width="100%" height="100%" filter="url(#grainE)" /></svg>
          <label onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); void send(e.dataTransfer.files?.[0]); }}
            style={{ position: "relative", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 14, minHeight: 300, border: `1.5px dashed ${drag ? "#111" : "rgba(255,255,255,.9)"}`, borderRadius: 16, background: drag ? "rgba(255,255,255,.45)" : "rgba(255,255,255,.22)", cursor: "pointer", textAlign: "center", padding: 32, transition: "background .2s" }}>
            <span style={{ width: 56, height: 56, borderRadius: "50%", background: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center", boxShadow: "0 1px 2px rgba(0,0,0,.06)" }}>
              {busy ? <span style={{ width: 22, height: 22, borderRadius: "50%", border: "2px solid #E5E5E5", borderTopColor: "#1F1F1F", animation: "spin .9s linear infinite" }} /> : <Upload size={24} strokeWidth={1.5} />}
            </span>
            <span style={{ fontSize: 26, fontWeight: 500, letterSpacing: "-0.03em" }}>{busy ? "Uploading…" : drag ? "Drop to process" : "Drop an invoice PDF"}</span>
            <span style={{ fontSize: 14, color: "#3A3A3A" }}>Typed or scanned · one invoice per file · up to {MAX_MB} MB</span>
            <input ref={input} type="file" accept="application/pdf,.pdf" aria-label="Choose an invoice PDF" onChange={(e) => { void send(e.target.files?.[0]); e.target.value = ""; }}
              style={{ position: "absolute", inset: 0, opacity: 0, cursor: "pointer" }} disabled={busy} />
            <span className="btn btn-dark" style={{ position: "relative", pointerEvents: "none" }}>Choose file</span>
          </label>
        </section>

        {err && (
          <div role="alert" style={{ display: "flex", gap: 10, alignItems: "center", padding: "12px 16px", borderRadius: 12, background: "#FDECE4", color: "#8A2D08", fontSize: 13.5, marginTop: -12 }}>
            <AlertCircle size={16} />{err}
          </div>
        )}

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 16, justifyContent: "space-between" }}>
          <button type="button" className="btn btn-light" onClick={() => setPickerOpen(true)}>
            <Layers size={15} strokeWidth={1.5} />or choose a test invoice
            <kbd className="mono" style={{ fontSize: 11, color: "var(--muted)", border: "1px solid #E2E2E2", borderRadius: 6, padding: "0 6px", background: "var(--panel)" }}>Ctrl K</kbd>
          </button>
          <ReplaySwitch />
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(240px,1fr))", gap: 14 }}>
          {[
            ["Reads", "The AI extracts fields", "Vendor, numbers, dates, lines and bank details. That is all the AI does."],
            ["Checks", "11 steps, every value on the page", "Each value is found on the page by text layer or OCR. If it can’t be read confidently, it can’t be approved."],
            ["Decides", "Named rules, never the AI", "R01–R61 decide approve, partial, hold or reject, and name who acts next."],
          ].map(([e, t, d]) => (
            <div key={e} className="card" style={{ padding: 18, display: "flex", flexDirection: "column", gap: 8 }}>
              <span className="eyebrow">{e}</span>
              <span style={{ fontSize: 15, fontWeight: 500, letterSpacing: "-0.01em" }}>{t}</span>
              <span style={{ fontSize: 13.5, color: "var(--muted)", lineHeight: 1.5 }}>{d}</span>
            </div>
          ))}
        </div>

        {rows.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}><span className="eyebrow">Recent runs</span><Link to="/history" className="link-quiet">All runs</Link></div>
            <div className="card" style={{ overflow: "hidden" }}>
              {rows.map((r, i) => (
                <Link key={r.run_id} to={`/runs/${r.run_id}`} style={{ display: "flex", alignItems: "center", gap: 14, padding: "12px 16px", borderTop: i ? "1px solid var(--line-2)" : 0, textDecoration: "none", color: "var(--ink)", fontSize: 13.5 }}>
                  <span className="mono" style={{ width: 44, fontSize: 12, color: "var(--muted)" }}>{r.scenario ?? "—"}</span>
                  <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.invoice_no ?? r.filename} · {r.vendor_name ?? "unknown vendor"}{r.vendor_confirmed === false && r.vendor_name ? " (unconfirmed)" : ""}</span>
                  <span className="mono num" style={{ fontSize: 12.5 }}>{money(r.total)}</span>
                  {r.decision && <span className="pill" style={decisionPill(r.decision)}>{DECISION[r.decision].short}</span>}
                </Link>
              ))}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
