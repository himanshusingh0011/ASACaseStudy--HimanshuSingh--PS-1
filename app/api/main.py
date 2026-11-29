"""HTTP API for the run view and the dashboard.

    .venv\\Scripts\\python -m uvicorn app.api.main:app --port 8000

Runs:       POST /api/runs (upload)           POST /api/runs/sample/{file}   (a bundled test invoice)
            GET  /api/runs/{id}/events        live progress (Server-Sent Events)
            GET  /api/runs/{id}               full result: decision, stages, findings, grounded values
            GET  /api/runs/{id}/pages/{n}.png page image (bboxes in the result are in PDF points)
Overview:   GET  /api/dashboard   /api/queues   /api/runs   /api/reference   /api/samples   /api/rules
Demo:       POST /api/admin/reset  (history back to the seed state)

API keys never leave the server: /api/config only says whether a provider is configured.
"""
from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

import pymupdf
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..config import DATA_DIR, ROOT, RUNTIME_DIR, Settings, get_settings
from ..db import Database
from ..ledger import po_usage
from ..pipeline.runner import Pipeline
from ..reference import load_reference
from ..rules_catalog import RULES, STAGES
from .runs import RunManager, RunState

MAX_UPLOAD_MB = 30          # hard cap on what the server reads; S1 applies the business limit (R01)
SAMPLES_DIR = DATA_DIR / "invoices"
EXPECTED = ROOT / "tests" / "expected_outcomes.json"
UI_DIST = ROOT / "ui" / "dist"


def _safe_name(name: str | None) -> str:
    base = Path(name or "invoice.pdf").name
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip() or "invoice.pdf"
    return base[:120]


def _sse(event: dict) -> str:
    return f"event: {event.get('type', 'message')}\ndata: {json.dumps(event, default=str)}\n\n"


def create_app(settings: Settings | None = None, db_path: str | Path | None = None,
               mode: str | None = None, uploads_dir: Path | None = None) -> FastAPI:
    settings = settings or get_settings()
    reference = load_reference()
    seed = load_reference().ledger
    db = Database(db_path or settings.db_path, seed=seed)
    pipeline = Pipeline(settings=settings, reference=reference, mode=mode, db=db)
    runs = RunManager(pipeline, uploads_dir or RUNTIME_DIR / "uploads")

    @asynccontextmanager
    async def lifespan(_app):
        yield
        runs.shutdown()
        db.close()

    app = FastAPI(title="Invoice processing (PS-1)", version=settings.rules_version, lifespan=lifespan)
    app.state.db, app.state.runs, app.state.pipeline = db, runs, pipeline
    app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
                       allow_methods=["GET", "POST"], allow_headers=["*"])

    # ------------------------------------------------------------------ info
    @app.get("/api/health")
    def health():
        return {"ok": True, "rules_version": settings.rules_version}

    @app.get("/api/config")
    def config():
        r = settings.rules
        return {"rules_version": settings.rules_version,
                "extraction_mode": pipeline.chain.mode,
                "providers": {"gemini": bool(settings.gemini_api_key),
                              "groq": bool(settings.groq_api_key and settings.groq_model)},
                "company": r.get("company", {}).get("name"),
                "policies": {"overbilling": r["amounts"]["overbilling"],
                             "po_inference": r["po_match"]["inference"],
                             "auto_approve_ceiling": r["amounts"]["auto_approve_ceiling"],
                             "price_tolerance": r["po_match"]["price_tolerance"],
                             "max_upload_mb": r["ingest"]["max_upload_mb"],
                             "max_pages": r["ingest"]["max_pages"]},
                "stages": STAGES}

    @app.get("/api/rules")
    def rules():
        return RULES

    @app.get("/api/samples")
    def samples():
        expected = json.loads(EXPECTED.read_text(encoding="utf-8")) if EXPECTED.exists() else {}
        out = []
        for p in sorted(SAMPLES_DIR.glob("*.pdf")):
            e = expected.get(p.name, {})
            out.append({"file": p.name, "scenario": e.get("scenario"), "title": e.get("title"),
                        "scanned": e.get("has_text_layer") is False, "size_kb": round(p.stat().st_size / 1024, 1),
                        "expected": {k: e.get(k) for k in ("decision", "approved_amount", "held_amount",
                                                           "owner_queue", "rules_must_fire")} if e else None})
        return out

    # ------------------------------------------------------------------ runs
    def _started(state: RunState) -> dict:
        return {"run_id": state.run_id, "filename": state.filename, "source": state.source,
                "events": f"/api/runs/{state.run_id}/events", "result": f"/api/runs/{state.run_id}"}

    Mode = Query(None, pattern="^(auto|live|replay)$",
                 description="extraction for this run only; replay shows the simulated EC7 misread")

    @app.post("/api/runs", status_code=202)
    async def upload(file: UploadFile = File(...), mode: str | None = Mode):
        data = await file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"File larger than {MAX_UPLOAD_MB} MB.")
        if not data:
            raise HTTPException(400, "Empty file.")
        return _started(runs.start(data, _safe_name(file.filename), "upload", mode))

    @app.post("/api/runs/sample/{name}", status_code=202)
    def run_sample(name: str, mode: str | None = Mode):
        path = SAMPLES_DIR / Path(name).name
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise HTTPException(404, "No such sample invoice.")
        return _started(runs.start(path.read_bytes(), path.name, "sample", mode))

    expected_by_file = json.loads(EXPECTED.read_text(encoding="utf-8")) if EXPECTED.exists() else {}

    def _row(r: dict, res: dict | None = None) -> dict:
        """A history row plus what a list needs to show: the vendor as printed and whether it was confirmed."""
        res = res if res is not None else (db.run(r["run_id"]) or {})
        d = res.get("decision") or {}
        printed = (((res.get("invoice") or {}).get("fields") or {}).get("vendor_name") or {}).get("value")
        vendor = pipeline.reference.vendors.get(r.get("vendor_id") or "") if d.get("vendor_confirmed") else None
        return dict(r, vendor_name=(vendor or {}).get("legal_name") or printed,
                    vendor_confirmed=bool(d.get("vendor_confirmed")),
                    scenario=(expected_by_file.get(r["filename"]) or {}).get("scenario"),
                    source=(res.get("extraction_meta") or {}).get("source"))

    @app.get("/api/runs")
    def list_runs(limit: int = Query(100, ge=1, le=500)):
        live = [{"run_id": s.run_id, "filename": s.filename, "started_at": s.created_at, "decision": None,
                 "status": "running"} for s in list(runs._runs.values()) if not s.done]
        return live + [dict(_row(r), status="finished") for r in db.runs(limit)]

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        state = runs.get(run_id)
        if state and not state.done:
            stages = [e["stage"] for e in state.events if e["type"] == "stage_finished"]
            return {"run_id": run_id, "filename": state.filename, "status": "running", "stages": stages}
        if state and state.error:
            return {"run_id": run_id, "filename": state.filename, "status": "failed", "error": state.error}
        result = (state.result if state else None) or db.run(run_id)
        if result is None:
            raise HTTPException(404, "Unknown run.")
        return dict(result, status="finished")

    @app.get("/api/runs/{run_id}/events")
    async def events(run_id: str):
        state = runs.get(run_id)
        if state is None:
            stored = db.run(run_id)
            if stored is None:
                raise HTTPException(404, "Unknown run.")

            async def once():
                yield _sse({"type": "run_finished", "run_id": run_id, "result": stored})
            return StreamingResponse(once(), media_type="text/event-stream")

        async def stream():
            sent, idle = 0, 0.0
            while True:
                batch = state.events[sent:]
                for e in batch:
                    yield _sse(e)
                sent += len(batch)
                if state.done and sent >= len(state.events):
                    return
                if batch:
                    idle = 0.0
                else:
                    idle += 0.05
                    if idle >= 15:                     # keep proxies from closing a quiet stream
                        yield ": keep-alive\n\n"
                        idle = 0.0
                await asyncio.sleep(0.05)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def _pdf(run_id: str) -> Path:
        path = runs.file_path(run_id)
        if path is None:
            raise HTTPException(404, "File not available for this run.")
        return path

    @app.get("/api/runs/{run_id}/file")
    def run_file(run_id: str):
        return FileResponse(_pdf(run_id), media_type="application/pdf")

    @app.get("/api/runs/{run_id}/pages")
    def run_pages(run_id: str):
        try:
            with pymupdf.open(_pdf(run_id)) as doc:
                return [{"page": p.number + 1, "width": p.rect.width, "height": p.rect.height} for p in doc]
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, "The file cannot be opened as a PDF.")

    @app.get("/api/runs/{run_id}/pages/{page}.png")
    def run_page_png(run_id: str, page: int, dpi: int = Query(110, ge=50, le=200)):
        try:
            with pymupdf.open(_pdf(run_id)) as doc:
                if not 1 <= page <= doc.page_count:
                    raise HTTPException(404, "No such page.")
                png = doc[page - 1].get_pixmap(dpi=dpi).tobytes("png")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, "The file cannot be rendered.")
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    # ------------------------------------------------------------------ overview
    @app.get("/api/dashboard")
    def dashboard():
        rows = db.runs(500)
        results = [db.run(r["run_id"]) or {} for r in rows]
        by_decision = Counter(r["decision"] for r in rows if r["decision"])
        value = lambda key, dec=None: round(sum((r[key] or 0) for r in rows if dec is None or r["decision"] == dec), 2)  # noqa: E731
        rule_counts = Counter(rule for res in results for rule in (res.get("decision") or {}).get("rules_fired", []))
        queues = Counter(r["owner_queue"] for r in rows if r["owner_queue"] and r["decision"] != "APPROVED")
        sources = Counter((res.get("extraction_meta") or {}).get("source") or "none" for res in results)
        durations = [sum(s.get("duration_ms", 0) for s in res.get("stages", [])) for res in results if res]
        ledger = db.ledger()
        n = len(rows)
        return {
            "runs": n,
            "by_decision": dict(by_decision),
            "straight_through_rate": round(by_decision.get("APPROVED", 0) / n, 3) if n else None,
            "value": {"invoiced": value("total"), "approved": value("approved"), "held": value("held"),
                      "rejected": round(sum((r["total"] or 0) for r in rows if r["decision"] == "REJECTED"), 2)},
            "by_queue": [{"queue": q, "count": c} for q, c in queues.most_common()],
            "top_rules": [{"rule": k, "count": c, "title": RULES.get(k, {}).get("title")}
                          for k, c in rule_counts.most_common(12)],
            "extraction_sources": dict(sources),
            "median_run_ms": sorted(durations)[len(durations) // 2] if durations else None,
            "payment_blocks": [{"invoice_no": e["invoice_no"], "vendor_id": e["vendor_id"],
                                "reason": e.get("payment_block_reason")} for e in ledger if e.get("payment_block")],
            "recent": [_row(r, res) for r, res in zip(rows[:10], results[:10])],
        }

    @app.get("/api/queues")
    def queues():
        out: dict[str, list] = {}
        for r in db.runs(500):
            if r["decision"] in ("ON_HOLD", "PARTIALLY_APPROVED") and r["owner_queue"]:
                res = db.run(r["run_id"]) or {}
                d = res.get("decision") or {}
                row = _row(r, res)
                out.setdefault(r["owner_queue"], []).append({
                    "run_id": r["run_id"], "invoice_no": r["invoice_no"], "vendor_id": r["vendor_id"],
                    "vendor_name": row["vendor_name"], "vendor_confirmed": row["vendor_confirmed"],
                    "scenario": row["scenario"], "filename": r["filename"], "decision": r["decision"],
                    "total": r["total"], "held": r["held"], "headline": d.get("headline"),
                    "next_action": d.get("next_action"), "at": r["started_at"]})
        return out

    @app.get("/api/reference")
    def reference_data():
        ledger = pipeline.reference.ledger
        vendors = [{k: v[k] for k in ("vendor_id", "legal_name", "tax_id", "status", "payment_terms_days")}
                   | {"bank_account_last4": v["bank_account"][-4:], "phone": v["phone"]}
                   for v in pipeline.reference.vendors.values()]
        pos = []
        for po in pipeline.reference.purchase_orders.values():
            used = po_usage(ledger, po["po_number"])
            pos.append({k: po[k] for k in ("po_number", "vendor_id", "po_date", "currency", "tax_rate", "status",
                                           "po_value")} | {"lines": [
                {"line_no": ln["line_no"], "sku": ln["sku"], "description": ln["description"], "qty": ln["qty"],
                 "unit_price": ln["unit_price"], "approved_qty": used.get(ln["sku"], {}).get("qty", 0.0),
                 "open_qty": ln["qty"] - used.get(ln["sku"], {}).get("qty", 0.0)} for ln in po["lines"]]})
        return {"vendors": vendors, "purchase_orders": pos, "ledger_size": len(ledger)}

    @app.post("/api/admin/reset")
    def reset():
        with pipeline._ledger_lock:
            db.reset(load_reference().ledger)
            pipeline.reference.ledger = db.ledger()
        return {"ok": True, "ledger_size": len(pipeline.reference.ledger)}

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown_api(rest: str):
        # Unknown API paths get a plain 404, never the UI page or a 405 from the static files below.
        raise HTTPException(404, "unknown API path")

    if UI_DIST.exists():                               # the built UI, served by the same process
        app.mount("/", _SpaFiles(directory=UI_DIST, html=True), name="ui")
    return app


class _SpaFiles(StaticFiles):
    """Serve the UI; any unknown path that is not an API call gets index.html (client-side routes like /runs/abc)."""

    async def get_response(self, path, scope):
        url_path = path.replace("\\", "/")             # Starlette gives an OS path (backslashes on Windows)
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or url_path.startswith(("api", "assets/")):
                raise                                  # a missing asset is a real 404, not the page
            response = await super().get_response("index.html", scope)
        # Built assets have a content hash in their name, so they can be kept forever. The page that
        # points at them must be re-checked every time, or a browser keeps running an old build.
        if url_path.startswith("assets/") and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


def __getattr__(name: str):
    """`uvicorn app.api.main:app` builds the app on first access (not at import, so tests stay isolated)."""
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
