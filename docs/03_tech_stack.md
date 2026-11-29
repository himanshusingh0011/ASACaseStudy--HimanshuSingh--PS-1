# PS-1 · Tech Stack

> The choices follow three goals: the **demo must not break**, every decision must be **explainable**, and running it costs **$0**. Boring, well-known tools win.

| Layer | Choice | Why this, not something else |
|---|---|---|
| Language | **Python 3.13** | Best PDF/OCR ecosystem. The whole pipeline, rules and generator are in one language |
| PDF handling | **PyMuPDF** | Text layer with positions, font/colour per span, drawings (needed for tamper and hidden-text checks), page rendering. The same library from the Adobe hackathon project |
| Extraction (LLM) | **Free tiers, behind one provider-neutral interface:** Google **Gemini** (AI Studio key, primary) → **Groq** (backup) → **replay**. JSON-schema output, vision for scans | Reads native and scanned invoices and returns schema-valid JSON. Used **only** to read; it never decides (P1). Any provider can be swapped in by config (see below) |
| Extraction cache | Results stored by the PDF's **SHA-256** | The same file never calls an AI twice: demo files use free quota once, then cost nothing and run faster |
| Extraction modes | **Live** (provider chain) / **Replay** (recorded responses) | Replay makes tests deterministic and is the last fallback if every provider is down or out of quota during the demo |
| OCR (second reading for scans) | **RapidOCR** (ONNX, pip-installable), Tesseract as fallback | An independent reading for grounding and for settling misreads (R12). No system install needed, so it deploys anywhere |
| Fuzzy matching | **rapidfuzz** + a small confusables map + `unicodedata` script check | Name and description similarity. Look-alike (homoglyph) detection for R34 |
| Rules | **Plain Python functions**, one per rule ID, thresholds in `config/rules.yaml`, versioned | Easy to read in the interview, easy to unit test, nothing hidden in a framework |
| Storage | **SQLite** | Ledger, runs, stage events, findings. One file, no server, enough for the demo |
| API | **FastAPI** + **Server-Sent Events** | REST for upload, runs and ledger. SSE streams each stage to the live run view as it happens |
| Frontend | Designed with Claude Design (screens kept in `docs/ui/design_export`) → **React 18 + Vite + TypeScript** in `ui/`, plain CSS from the design's tokens, lucide icons, Geist fonts bundled locally. Built into static files served by FastAPI | Live run view (Server-Sent Events) + dashboard. The API contract was fixed first, so the UI was designed separately. No UI framework or chart library: every chart is a few divs, which keeps the bundle small (~95 KB gzipped) |
| Tests | **pytest**: unit tests per rule + one scenario test per test-data file | "Every edge case I demo is also an automated test" |
| Test data | **reportlab** (native PDFs), **PyMuPDF** (tamper edits, rendering), **Pillow + numpy** (scan effects), **PyYAML** (spec) | See `02_test_data_plan.md` §5 |
| Deployment | **One Docker container** (API + built frontend + SQLite) on a free host (Render / Koyeb / Hugging Face Spaces, decided at deploy time) | A single live URL to submit. Free hosts sleep when idle, so open the link a few minutes before the interview |

## Extraction providers and the free-tier strategy

Free tiers are small and change often (late 2026 reports range from ~20 requests/day on the newest Gemini Flash to a few hundred on Flash-Lite; Groq allows ~30/min and a few hundred to ~1,000/day). Check the real numbers in AI Studio and the Groq console. The design makes small quotas enough:

| Measure | Effect |
|---|---|
| **Cache by file hash** | Each demo PDF uses one request, ever |
| **Two model sizes** | Light model (e.g. Gemini Flash-Lite) for native PDFs, which also send the text layer; the stronger Flash model only for scans |
| **Provider chain** | Gemini → Groq on rate-limit (HTTP 429), timeout or error → replay. Every run records which provider answered |
| **Same contract for every provider** | One JSON schema and one prompt; each response is validated against the schema. A provider that returns invalid JSON counts as a failure and the chain moves on |
| **Upload limits on the public link** | PDF only, ≤ 5 pages, ≤ 10 MB, a few uploads per minute per visitor, optional access code, so strangers can't use up the daily quota |
| **Keys only on the server** | `GEMINI_API_KEY`, `GROQ_API_KEY` as host environment variables. Never in the repo or the browser. `.env` is git-ignored |

**Stated limit (interview point):** free tiers may use inputs to improve the provider's models. That's fine for fictional test data. For real company invoices the same interface would point at a paid, no-retention tier; it's a configuration change, not a redesign.

**Development:** a local vision model through Ollama can be added as one more provider, for unlimited testing without using quota. It's optional and needs a capable GPU.

## Repository layout

```
Zamp_Solution/
├─ docs/                      process map, test plan, this file
├─ data/
│  ├─ scenarios.yaml          single source of truth for all test data + expected outcomes
│  ├─ reference/              generated: vendor_master.csv, purchase_orders.csv, po_lines.csv, invoice_ledger_seed.json
│  └─ invoices/               generated: scenario PDFs (+ history/ for seeded invoices)
├─ assets/fonts/              DejaVu Sans (Unicode, needed for the Cyrillic look-alike)
├─ scripts/
│  ├─ generate_test_data.py   one command → all reference data, PDFs, expected outcomes
│  ├─ verify_test_data.py     checks every generated file has the properties its scenario needs
│  └─ testgen/                generator modules (spec, templates, effects, writers)
├─ app/                       (next) pipeline stages, rules, API
└─ tests/
   └─ expected_outcomes.json  generated from the spec, never from the pipeline
```

## Setup

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\generate_test_data.py
.venv\Scripts\python scripts\verify_test_data.py
```
