"""HTTP API: upload or pick a sample, follow it live, read the result, see the overview."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from conftest import scenario


@pytest.fixture
def client(settings, tmp_path):
    app = create_app(settings, db_path=":memory:", mode="replay", uploads_dir=tmp_path / "uploads")
    with TestClient(app) as c:
        yield c


def wait(client, run_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"/api/runs/{run_id}").json()
        if r["status"] != "running":
            return r
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def sse_events(client, run_id):
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events") as resp:
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_health_and_config_never_expose_keys(client, settings):
    assert client.get("/api/health").json()["ok"]
    cfg = client.get("/api/config").json()
    assert cfg["policies"]["overbilling"] == "partial" and cfg["stages"]["S4"] == "Ground"
    body = json.dumps(cfg)
    if settings.gemini_api_key:
        assert settings.gemini_api_key not in body
    assert isinstance(cfg["providers"]["gemini"], bool)


def test_samples_list_every_test_invoice(client):
    samples = client.get("/api/samples").json()
    assert len(samples) == 25
    ec1 = next(s for s in samples if s["scenario"] == "EC1")
    assert ec1["expected"]["decision"] == "PARTIALLY_APPROVED"


def test_sample_run_streams_every_stage_then_the_decision(client):
    start = client.post("/api/runs/sample/EC1_apex_INV-AIS-1069.pdf")
    assert start.status_code == 202
    run_id = start.json()["run_id"]
    events = sse_events(client, run_id)
    types = [e["type"] for e in events]
    assert types[0] == "run_started" and types[-1] == "run_finished"
    finished = [e["stage"]["key"] for e in events if e["type"] == "stage_finished"]
    assert finished == ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11"]
    result = client.get(f"/api/runs/{run_id}").json()
    assert result["status"] == "finished"
    assert result["decision"]["decision"] == "PARTIALLY_APPROVED"
    assert result["decision"]["approved_amount"] == 5346.0
    assert result["invoice"]["fields"]["total"]["grounded"] is True


def test_upload_runs_the_same_pipeline(client):
    data = scenario("EC6").read_bytes()
    r = client.post("/api/runs", files={"file": ("../../evil name.pdf", data, "application/pdf")})
    assert r.status_code == 202
    assert r.json()["filename"] == "evil name.pdf"                     # path stripped
    result = wait(client, r.json()["run_id"])
    assert result["decision"]["owner_queue"] == "FRAUD_REVIEW"


def test_garbage_upload_still_gets_a_decision(client):
    r = client.post("/api/runs", files={"file": ("x.pdf", b"hello", "application/pdf")})
    result = wait(client, r.json()["run_id"])
    assert result["decision"]["decision"] == "ON_HOLD"
    assert client.get(f"/api/runs/{r.json()['run_id']}/pages").status_code == 422


def test_empty_upload_and_unknown_things_are_rejected(client):
    assert client.post("/api/runs", files={"file": ("x.pdf", b"", "application/pdf")}).status_code == 400
    assert client.post("/api/runs/sample/nope.pdf").status_code == 404
    assert client.post("/api/runs/sample/..%2F..%2Fconfig%2Frules.yaml").status_code == 404
    assert client.get("/api/runs/doesnotexist").status_code == 404
    assert client.get("/api/runs/doesnotexist/events").status_code == 404


def test_page_images_and_sizes_for_highlighting(client):
    run_id = client.post("/api/runs/sample/HP_apex_INV-AIS-1072.pdf").json()["run_id"]
    wait(client, run_id)
    pages = client.get(f"/api/runs/{run_id}/pages").json()
    assert pages[0]["page"] == 1 and pages[0]["width"] > 500
    png = client.get(f"/api/runs/{run_id}/pages/1.png?dpi=60")
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG"
    assert client.get(f"/api/runs/{run_id}/pages/9.png").status_code == 404
    assert client.get(f"/api/runs/{run_id}/file").content[:4] == b"%PDF"


def test_dashboard_queues_and_reference_reflect_history(client):
    for name in ("HP_apex_INV-AIS-1072.pdf", "EC8_ironclad_INV-ICF-0419.pdf", "EC1_apex_INV-AIS-1069.pdf"):
        wait(client, client.post(f"/api/runs/sample/{name}").json()["run_id"])
    dash = client.get("/api/dashboard").json()
    assert dash["runs"] == 3
    assert dash["by_decision"] == {"APPROVED": 1, "ON_HOLD": 1, "PARTIALLY_APPROVED": 1}
    assert dash["value"]["approved"] == pytest.approx(6723.0 + 5346.0)
    assert any(b["invoice_no"] == "INV-ICF-0418" for b in dash["payment_blocks"])
    assert {r["rule"] for r in dash["top_rules"]} >= {"R44", "R61"}
    q = client.get("/api/queues").json()
    assert q["MANAGER_APPROVAL"][0]["invoice_no"] == "INV-ICF-0419"
    assert q["PROCUREMENT"][0]["decision"] == "PARTIALLY_APPROVED"
    ref = client.get("/api/reference").json()
    po1001 = next(p for p in ref["purchase_orders"] if p["po_number"] == "PO-1001")
    assert [ln["open_qty"] for ln in po1001["lines"]] == [0, 0]       # EC1 used the rest of the PO
    assert all("bank_account" not in v for v in ref["vendors"])        # only the last 4 digits


def test_reset_puts_history_back(client):
    wait(client, client.post("/api/runs/sample/HP_apex_INV-AIS-1072.pdf").json()["run_id"])
    again = wait(client, client.post("/api/runs/sample/HP_apex_INV-AIS-1072.pdf").json()["run_id"])
    assert again["decision"]["decision"] == "REJECTED"                 # same file twice
    assert client.post("/api/admin/reset").json()["ledger_size"] == 6
    fresh = wait(client, client.post("/api/runs/sample/HP_apex_INV-AIS-1072.pdf").json()["run_id"])
    assert fresh["decision"]["decision"] == "APPROVED"
    assert client.get("/api/dashboard").json()["runs"] == 1


def test_finished_run_events_replay_from_the_database(client):
    run_id = client.post("/api/runs/sample/HP02_meridian_MOS-5571.pdf").json()["run_id"]
    wait(client, run_id)
    client.app.state.runs._runs.clear()                               # as after a server restart
    events = sse_events(client, run_id)
    assert [e["type"] for e in events] == ["run_finished"]
    assert events[0]["result"]["decision"]["decision"] == "APPROVED"


def test_per_run_mode_switch(client):
    assert client.post("/api/runs/sample/EC7_meridian_MOS-5560_scan.pdf?mode=bogus").status_code == 422
    run_id = client.post("/api/runs/sample/EC7_meridian_MOS-5560_scan.pdf?mode=replay").json()["run_id"]
    result = wait(client, run_id)
    assert "R12" in result["decision"]["rules_fired"] and result["decision"]["approved_amount"] == 2851.20
    assert result["extraction_meta"]["source"] == "replay:simulated"


def test_a_text_file_renamed_pdf_is_held_with_a_clear_ask(client):
    """Gets past the browser's checks (name ends in .pdf); S1 must catch it from the bytes."""
    start = client.post("/api/runs", files={"file": ("renamed.pdf", b"Invoice 123 total 500", "application/pdf")})
    res = wait(client, start.json()["run_id"])
    d = res["decision"]
    assert d["decision"] == "ON_HOLD" and d["owner_queue"] == "AP_REVIEW" and d["rules_fired"] == ["R01"]
    assert "n/a" not in d["headline"]                       # no amount when nothing was read
    assert d["next_action"] == "Ask the vendor for the invoice as a PDF."
    assert client.get("/api/config").json()["policies"]["max_upload_mb"] > 0   # the UI's upload limit


def test_the_ui_page_is_never_cached_but_its_assets_are(client):
    from app.api.main import UI_DIST
    if not (UI_DIST / "index.html").exists():
        pytest.skip("UI not built")
    page = client.get("/runs/anything")                     # a client-side route gets the page
    assert page.status_code == 200 and page.headers["cache-control"] == "no-cache"
    asset = next((UI_DIST / "assets").glob("*.js")).name
    assert "immutable" in client.get(f"/assets/{asset}").headers["cache-control"]
    assert client.get("/assets/missing.js").status_code == 404
