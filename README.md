# Zamp_Solution

Zamp ASA case study, **PS-1: invoice processing, from PDF to a reasoned AP decision.**

- [Process map](docs/01_process_map.md): principles, assumptions, pipeline stages, rules catalogue, decision model, output format
- [Test data & edge-case plan](docs/02_test_data_plan.md): reference data, hand-checked scenarios, demo order
- [Tech stack](docs/03_tech_stack.md): what each tool is for and why

## Quick start

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\generate_test_data.py   # all reference data, invoice PDFs, expected outcomes
.venv\Scripts\python scripts\verify_test_data.py     # checks every file has the property its scenario needs
.venv\Scripts\python scripts\make_replay_fixtures.py # offline extraction answers for every test file
.venv\Scripts\python -m pytest -q                      # pipeline tests
.venv\Scripts\python -m app.cli run-all --mode replay --check   # every test invoice, no network, compared with the expected outcome
```

Other commands:

```powershell
.venv\Scripts\python -m app.cli run data\invoices\EC1_apex_INV-AIS-1069.pdf   # one invoice, every stage and finding
.venv\Scripts\python -m app.cli run-all --db      # also keep history in data\runtime\invoices.db (SQLite)
.venv\Scripts\python -m app.cli reset-db          # put that history back to the seed state
```

### API (for the run view and dashboard)

```powershell
.venv\Scripts\python -m uvicorn app.api.main:app --port 8000     # then open http://localhost:8000/docs
```

| Endpoint | What it does |
|---|---|
| `POST /api/runs` (file upload) · `POST /api/runs/sample/{file}` | start a run, returns its id at once; `?mode=replay` uses the offline answers for this run (shows EC7's simulated misread being caught) |
| `GET /api/runs/{id}/events` | live progress as Server-Sent Events: every stage as it finishes, then the decision. Opening it late replays what already happened |
| `GET /api/runs/{id}` | full result: decision, headline, next action, every stage and finding, every value with where it was found on the page |
| `GET /api/runs/{id}/pages/{n}.png` · `/pages` · `/file` | page images and sizes, so the UI can draw a box around each value (boxes are in PDF points) |
| `GET /api/dashboard` · `/api/queues` · `/api/runs` | totals, straight-through rate, value approved / held, queues, most frequent rules, payment blocks |
| `GET /api/reference` · `/api/samples` · `/api/rules` · `/api/config` | vendors (bank shown as last 4 digits only), PO balances, test invoices, rule titles, policies (never the keys) |
| `POST /api/admin/reset` | history back to the seed state, for a fresh demo |

### UI

A React app in [ui/](ui/) (Vite + TypeScript), built from the Claude Design screens in [docs/ui/design_export](docs/ui/design_export) and wired to the API above. Needs Node 18+.

```powershell
cd ui; npm install; npm run build; cd ..
.venv\Scripts\python -m uvicorn app.api.main:app --port 8000     # UI at http://localhost:8000, API under /api
```

While editing the UI, run `npm run dev` in `ui/` instead (http://localhost:5173, calls to `/api` go to port 8000).

| Page | What it shows |
|---|---|
| Process invoice `/` | drop a PDF or press Ctrl K to pick a test invoice; switch to offline (replay) answers |
| Run view `/runs/{id}` | the 11 stages ticking in live, the decision card, findings with evidence (bars, digit votes, hidden text, look-alike letters, duplicate comparisons), every value boxed on the page, audit trail and JSON download |
| Scenario library `/scenarios` | the 25 test invoices, expected vs actual; "Run all" resets history and checks every one |
| Work queues · Dashboard · Run history | who owns each held invoice and what to do next; totals, straight-through rate, top rules, payment blocks; every run filterable |
| Vendors & POs · Rules & policies | the reference data the agent checks against; how it decides, current policy switches, every rule |

Demo pace (top right) slows the stage ticks for a recording without changing results.

### Deploy (one Docker container)

The [Dockerfile](Dockerfile) builds the UI and runs the API on port 7860, so it runs as a Hugging Face Space (Docker, free CPU) or on any host that takes a Dockerfile. Test it locally first:

```powershell
docker build -t invoice-agent .
docker run --rm -p 7860:7860 -e GEMINI_API_KEY invoice-agent      # http://localhost:7860, key passed from your shell
```

To a Hugging Face Space: `hf auth login` once, then `.venv\Scripts\python scripts\deploy_space.py <user>/invoice-agent`. The script uploads only the files git tracks (never `.env`); add `GEMINI_API_KEY` as a secret in the Space's settings. History resets when the Space restarts; without a key, or when the free quota runs out, runs fall back to the offline answers.

The API keeps history in `data/runtime/invoices.db`. Runs go through the same pipeline as the CLI, in background threads; history checks and writes (S7–S11) are serialised so two invoices can never use the same PO balance.

Without `--db`, every command starts from the seed history in memory, so results are reproducible. Policies are switches in [config/rules.yaml](config/rules.yaml): over-billing (`partial` / `hold_all` / `reject_and_request_new_invoice`), strict PO inference, the approval ceiling, tolerances.

Live extraction uses free-tier keys you set yourself as environment variables (or in a git-ignored `.env`): `GEMINI_API_KEY`, and optionally `GROQ_API_KEY` + `GROQ_MODEL`. Without keys the pipeline falls back to replay and says so in the run.

**Pipeline status:** all eleven stages are built and tested: S1 ingest, S2 integrity, S3 extraction, S4 grounding (text layer + local OCR), S5 consistency, S6 vendor, S7 PO match, S8 duplicates, S9 amounts, S10 decision, S11 record (SQLite). All 25 test invoices get their hand-written expected decision. The HTTP API with live progress and the UI are built; "Run all" in the scenario library shows 25 / 25 matching. Design brief: [docs/ui/claude_design_prompt.md](docs/ui/claude_design_prompt.md).

The single source of truth for test data is [data/scenarios.yaml](data/scenarios.yaml). Generated files are committed so the demo never depends on regeneration.
