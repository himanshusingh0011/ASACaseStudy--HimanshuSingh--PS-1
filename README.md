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

Without `--db`, every command starts from the seed history in memory, so results are reproducible. Policies are switches in [config/rules.yaml](config/rules.yaml): over-billing (`partial` / `hold_all` / `reject_and_request_new_invoice`), strict PO inference, the approval ceiling, tolerances.

Live extraction uses free-tier keys you set yourself as environment variables (or in a git-ignored `.env`): `GEMINI_API_KEY`, and optionally `GROQ_API_KEY` + `GROQ_MODEL`. Without keys the pipeline falls back to replay and says so in the run.

**Pipeline status:** all eleven stages are built and tested: S1 ingest, S2 integrity, S3 extraction, S4 grounding (text layer + local OCR), S5 consistency, S6 vendor, S7 PO match, S8 duplicates, S9 amounts, S10 decision, S11 record (SQLite). All 25 test invoices get their hand-written expected decision. Next: API with live progress, then the UI.

The single source of truth for test data is [data/scenarios.yaml](data/scenarios.yaml). Generated files are committed so the demo never depends on regeneration.
