import { useState } from "react";
import { Copy, Download } from "lucide-react";
import type { RunResult } from "../../api/types";
import { sourceLabel } from "../../lib/format";

export function downloadJson(result: RunResult) {
  const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `run_${result.run_id}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const t = (iso?: string) => (iso ? new Date(iso).toISOString().slice(11, 23) : "—");

export function AuditPanel({ result }: { result: RunResult }) {
  const [copied, setCopied] = useState(false);
  const meta = result.extraction_meta;
  const s3 = result.stages.find((s) => s.key === "S3")?.summary ?? {};
  const attempts = (meta?.attempts?.length ? meta.attempts : s3.attempts ?? []) as any[];
  const totalMs = result.stages.reduce((n, s) => n + (s.duration_ms || 0), 0);
  const maxMs = Math.max(1, ...result.stages.map((s) => s.duration_ms || 0));
  const copy = async () => { if (result.sha256) { await navigator.clipboard.writeText(result.sha256); setCopied(true); setTimeout(() => setCopied(false), 1200); } };
  return (
    <div className="card" style={{ padding: "18px 20px", display: "flex", flexDirection: "column", gap: 18 }}>
      <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "160px minmax(0,1fr)", gap: "10px 16px", fontSize: 13.5 }}>
        <dt style={{ color: "var(--muted)" }}>Run ID</dt><dd className="mono" style={{ margin: 0, fontSize: 12.5 }}>{result.run_id}</dd>
        <dt style={{ color: "var(--muted)" }}>File</dt><dd style={{ margin: 0, overflowWrap: "anywhere" }}>{result.filename}</dd>
        <dt style={{ color: "var(--muted)" }}>File SHA-256</dt>
        <dd style={{ margin: 0, display: "flex", alignItems: "center", gap: 8 }}>
          <span className="mono" style={{ fontSize: 12.5 }} title={result.sha256 ?? ""}>{result.sha256 ? `${result.sha256.slice(0, 10)}…${result.sha256.slice(-8)}` : "—"}</span>
          {result.sha256 && <button type="button" aria-label="Copy SHA-256" onClick={copy} style={{ background: "#FFFFFF", border: "1px solid #E2E2E2", borderRadius: 6, padding: "2px 6px", cursor: "pointer", display: "flex", alignItems: "center", gap: 4, fontSize: 11 }}><Copy size={12} />{copied ? "copied" : ""}</button>}
        </dd>
        <dt style={{ color: "var(--muted)" }}>Rules version</dt><dd className="mono" style={{ margin: 0, fontSize: 12.5 }}>{result.rules_version}</dd>
        <dt style={{ color: "var(--muted)" }}>Extraction</dt><dd style={{ margin: 0 }}>{sourceLabel(meta?.source)}{meta?.model && <> · <span className="mono" style={{ fontSize: 12.5 }}>{meta.model}</span></>}</dd>
        <dt style={{ color: "var(--muted)" }}>Attempts</dt>
        <dd style={{ margin: 0, display: "flex", flexDirection: "column", gap: 4 }}>
          {attempts.length ? attempts.map((a, i) => (
            <span key={i} style={{ fontSize: 13, color: a.ok ? "var(--ink)" : "#B23A0A" }}>
              <span className="mono" style={{ fontSize: 12 }}>{sourceLabel(a.source)}{a.model ? ` · ${a.model}` : ""}</span> · {a.ok ? "answered" : `failed${a.error ? `: ${String(a.error).slice(0, 120)}` : ""}`}{a.ms ? ` · ${a.ms} ms` : ""}
            </span>
          )) : <span style={{ color: "var(--muted-2)" }}>No model call recorded.</span>}
          {meta?.source === "cache" && <span style={{ fontSize: 12.5, color: "var(--muted)" }}>Answer served from the cache (same file hash), then grounded against this file again.</span>}
        </dd>
        <dt style={{ color: "var(--muted)" }}>Started → finished</dt>
        <dd className="mono num" style={{ margin: 0, fontSize: 12.5 }}>{t(result.started_at)} → {t(result.finished_at)} UTC · {totalMs} ms in stages</dd>
      </dl>
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <span className="eyebrow">Stage timings</span>
        {result.stages.map((s) => (
          <div key={s.key} style={{ display: "grid", gridTemplateColumns: "130px minmax(0,1fr) 60px", gap: 10, alignItems: "center", fontSize: 12 }}>
            <span className="mono" style={{ color: "var(--muted-2)" }}>{s.key} {s.name}</span>
            <span style={{ height: 6, background: "#F2F2F0", borderRadius: 999, overflow: "hidden", display: "flex" }}><span style={{ width: `${Math.max(1, (s.duration_ms / maxMs) * 100)}%`, background: s.status === "skipped" ? "#D4D4D4" : "#1F1F1F", borderRadius: 999 }} /></span>
            <span className="mono num" style={{ textAlign: "right", color: "var(--muted)" }}>{s.status === "skipped" ? "skipped" : `${s.duration_ms} ms`}</span>
          </div>
        ))}
      </div>
      <button type="button" className="btn btn-light" style={{ alignSelf: "flex-start" }} onClick={() => downloadJson(result)}><Download size={15} strokeWidth={1.5} />Download full JSON</button>
    </div>
  );
}
