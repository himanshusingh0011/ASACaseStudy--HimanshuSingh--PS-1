import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { ExternalLink, FileWarning } from "lucide-react";
import { api } from "../../api/client";
import type { PageSize, RunResult } from "../../api/types";

interface Box {
  key: string;
  page: number;
  bbox: [number, number, number, number];
  kind: "ground" | "vote" | "tamper" | "hidden";
  label: string;
  callout?: string;
}

/** Boxes to draw: every value found on the page, plus covered and hidden text from S2. */
function boxesFor(result: RunResult | null): Box[] {
  if (!result) return [];
  const out: Box[] = [];
  for (const f of Object.values(result.invoice?.fields ?? {})) {
    // Long free-text fields (notes, address) make large boxes that hide the values that matter.
    if (["notes_text", "vendor_address"].includes(f.name)) continue;
    if (f.grounded && f.where?.bbox && f.where.bbox[3] - f.where.bbox[1] < 40) {
      out.push({ key: `f:${f.name}`, page: f.where.page, bbox: f.where.bbox, kind: f.where.match === "exact" ? "ground" : "vote", label: f.name });
    }
  }
  for (const l of result.invoice?.lines ?? []) {
    if (l.grounded && l.where?.bbox) out.push({ key: `l:${l.index}`, page: l.where.page, bbox: l.where.bbox, kind: "ground", label: `line ${l.index}` });
  }
  result.stages.flatMap((s) => s.findings).forEach((f, i) => {
    const ev = f.evidence ?? {};
    if (f.rule === "R03" && ev.cover_box) {
      out.push({ key: `x:R03:${i}`, page: ev.page ?? 1, bbox: ev.cover_box, kind: "tamper", label: "covered text", callout: ev.hidden_original ? `Hidden under this box: ${ev.hidden_original}` : "Text hidden under a box" });
    }
    if (f.rule === "R04") {
      for (const s of (ev.spans ?? (ev.bbox ? [ev] : [])) as any[]) {
        const [x0, y0, x1, y1] = s.bbox;
        const pad = Math.max(0, (7 - (y1 - y0)) / 2);
        out.push({ key: `x:R04:${i}`, page: s.page ?? 1, bbox: [x0, y0 - pad, Math.max(x1, x0 + 40), y1 + pad], kind: "hidden", label: "hidden text", callout: "Hidden text (invisible to a person)" });
      }
    }
  });
  return out;
}

const STYLE: Record<Box["kind"], { idle: CSSProperties; lit: CSSProperties }> = {
  ground: { idle: { border: "1px solid rgba(31,138,91,.55)" }, lit: { border: "2px solid #1F8A5B", background: "rgba(31,138,91,.16)", animation: "boxPulse .9s ease-out 1" } },
  vote: { idle: { border: "1.5px solid rgba(183,121,31,.8)" }, lit: { border: "2px solid #B7791F", background: "rgba(183,121,31,.18)" } },
  tamper: { idle: { border: "1.5px solid #C2410C", background: "repeating-linear-gradient(135deg,rgba(194,65,12,.18) 0 4px,rgba(194,65,12,.05) 4px 8px)" }, lit: { border: "2px solid #C2410C", background: "repeating-linear-gradient(135deg,rgba(194,65,12,.3) 0 4px,rgba(194,65,12,.1) 4px 8px)" } },
  hidden: { idle: { border: "1.5px dashed #18181A", background: "rgba(24,24,26,.08)" }, lit: { border: "2px dashed #18181A", background: "rgba(24,24,26,.18)" } },
};

export function DocumentViewer({ runId, result, lit, onHover, onPick }: {
  runId: string; result: RunResult | null; lit: string[]; onHover: (k: string[]) => void; onPick: (key: string) => void;
}) {
  const [pages, setPages] = useState<PageSize[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [loaded, setLoaded] = useState<Record<number, boolean>>({});

  useEffect(() => {
    setPages(null); setFailed(false); setPage(1); setLoaded({});
    let alive = true;
    api.pages(runId).then((p) => alive && setPages(p)).catch(() => alive && setFailed(true));
    return () => { alive = false; };
  }, [runId]);

  const boxes = useMemo(() => boxesFor(result), [result]);
  const scanned = result?.stages.find((s) => s.key === "S1")?.summary?.kind === "scanned";
  const ocr = result?.stages.find((s) => s.key === "S4")?.summary?.text_source === "ocr";
  const hasVote = boxes.some((b) => b.kind === "vote");
  const hasTamper = boxes.some((b) => b.kind === "tamper" || b.kind === "hidden");

  // Jump to the page of a highlighted box.
  useEffect(() => {
    const b = boxes.find((x) => lit.includes(x.key));
    if (b && b.page !== page) setPage(b.page);
  }, [lit, boxes, page]);

  const size = pages?.find((p) => p.page === page);
  const pageBoxes = boxes.filter((b) => b.page === page);

  return (
    <section aria-label="Document viewer" className="card col-doc" style={{ padding: 14, display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span className="eyebrow">Document</span>
        {result && (scanned
          ? <span className="mono" style={{ fontSize: 10.5, letterSpacing: ".06em", color: "#6E4508", background: "#FDF3E1", borderRadius: 6, padding: "0 6px", lineHeight: "18px" }}>SCAN · OCR</span>
          : <span className="mono" style={{ fontSize: 10.5, letterSpacing: ".06em", color: "#3A3A3A", border: "1px solid #E2E2E2", borderRadius: 6, padding: "0 6px", lineHeight: "18px" }}>TYPED PDF</span>)}
        <span style={{ flex: 1 }} />
        {pages && pages.length > 1 && (
          <span style={{ display: "flex", gap: 4 }}>
            {pages.map((p) => <button key={p.page} type="button" onClick={() => setPage(p.page)} aria-pressed={p.page === page} className="mono" style={{ fontSize: 11.5, width: 24, height: 24, borderRadius: 6, border: "1px solid #E2E2E2", background: p.page === page ? "#111" : "#FFF", color: p.page === page ? "#FFF" : "#4A4A4A", cursor: "pointer" }}>{p.page}</button>)}
          </span>
        )}
        {pages && <span className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>{page} / {pages.length}</span>}
        <div style={{ display: "flex", border: "1px solid #E2E2E2", borderRadius: 999, overflow: "hidden" }}>
          <button type="button" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(1, +(z - 0.25).toFixed(2)))} style={{ background: "#FFFFFF", border: 0, width: 30, height: 28, cursor: "pointer", fontSize: 15, color: "#4A4A4A" }}>−</button>
          <span className="mono" style={{ fontSize: 11.5, lineHeight: "28px", padding: "0 4px", color: "#4A4A4A" }}>{Math.round(zoom * 100)}%</span>
          <button type="button" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(2.5, z + 0.25))} style={{ background: "#FFFFFF", border: 0, width: 30, height: 28, cursor: "pointer", fontSize: 15, color: "#4A4A4A" }}>+</button>
        </div>
        <a href={api.fileUrl(runId)} target="_blank" rel="noreferrer" aria-label="Open the original PDF" title="Open the original PDF" style={{ display: "flex", color: "#4A4A4A" }}><ExternalLink size={15} strokeWidth={1.5} /></a>
      </div>

      <div style={{ background: "#F4F4F2", borderRadius: 10, padding: 14, maxHeight: "calc(100vh - 210px)", overflow: "auto" }}>
        {failed ? (
          <div style={{ aspectRatio: "612/792", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 10, color: "var(--muted)", fontSize: 13.5, textAlign: "center", padding: 24 }}>
            <FileWarning size={28} strokeWidth={1.5} />This file can’t be shown as a PDF page.<span style={{ fontSize: 12.5 }}>The agent still gave it a safe decision.</span>
          </div>
        ) : !size ? (
          <div className="skeleton" style={{ aspectRatio: "612/792", width: "100%", borderRadius: 3 }} />
        ) : (
          <div style={{ position: "relative", width: `${zoom * 100}%`, aspectRatio: `${size.width}/${size.height}`, background: "#FFFFFF", borderRadius: 3, boxShadow: "0 1px 2px rgba(0,0,0,.06),0 10px 28px rgba(0,0,0,.07)" }}>
            {!loaded[page] && <div className="skeleton" style={{ position: "absolute", inset: 0, borderRadius: 3 }} />}
            <img src={api.pageUrl(runId, page, zoom > 1.5 ? 160 : 110)} alt={`Page ${page} of ${result?.filename ?? "the invoice"}`} onLoad={() => setLoaded((l) => ({ ...l, [page]: true }))}
              style={{ position: "absolute", inset: 0, width: "100%", height: "100%", borderRadius: 3, opacity: loaded[page] ? 1 : 0, transition: "opacity .3s" }} />
            {loaded[page] && pageBoxes.map((b, i) => {
              const on = lit.includes(b.key);
              const [x0, y0, x1, y1] = b.bbox;
              return (
                <div key={`${b.key}-${i}`}>
                  <button type="button" aria-label={`Highlight: ${b.label}`} onMouseEnter={() => onHover([b.key])} onMouseLeave={() => onHover([])} onClick={() => onPick(b.key)}
                    style={{ position: "absolute", left: `${((x0 - 1.5) / size.width) * 100}%`, top: `${((y0 - 1.5) / size.height) * 100}%`, width: `${((x1 - x0 + 3) / size.width) * 100}%`, height: `${((y1 - y0 + 3) / size.height) * 100}%`, borderRadius: 2, padding: 0, background: "transparent", cursor: "pointer", transition: "background .15s", ...(on ? STYLE[b.kind].lit : STYLE[b.kind].idle) }} />
                  {b.callout && (
                    <span className="mono" style={{ position: "absolute", left: `${(x0 / size.width) * 100}%`,
                      // Near the bottom of the page, show the callout above the box so it isn't clipped.
                      ...(y1 / size.height > 0.85 ? { bottom: `calc(${(1 - y0 / size.height) * 100}% + 8px)` } : { top: `calc(${(y1 / size.height) * 100}% + 8px)` }), background: b.kind === "tamper" ? "#9A3412" : "#18181A", color: "#FFFFFF", borderRadius: 8, padding: "5px 9px", fontSize: 11, whiteSpace: "nowrap", pointerEvents: "none", zIndex: 2, boxShadow: "0 4px 14px rgba(0,0,0,.15)" }}>
                      {b.callout}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="mono" style={{ display: "flex", flexWrap: "wrap", gap: 12, fontSize: 11.5, color: "var(--muted-2)" }}>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 12, height: 9, border: "1.5px solid #1F8A5B", borderRadius: 2 }} />found on page{ocr ? " (OCR)" : ""}</span>
        {hasVote && <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 12, height: 9, border: "1.5px solid #B7791F", borderRadius: 2 }} />settled by vote</span>}
        {hasTamper && <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}><span aria-hidden="true" style={{ width: 12, height: 9, border: "1.5px solid #C2410C", borderRadius: 2, background: "rgba(194,65,12,.15)" }} />covered or hidden text</span>}
        <span style={{ color: "var(--muted)" }}>{result ? "Hover a value to locate it" : "Boxes appear once values are grounded"}</span>
      </div>
    </section>
  );
}
