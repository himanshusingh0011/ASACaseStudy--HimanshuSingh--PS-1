# Prompt for Claude Design: Invoice Agent UI

> Paste everything below the line into Claude Design. Attach nothing else; every data shape it needs is inside.

---

## 1. What you are designing

A web app for an **AI invoice-processing agent**. An accounts-payable (AP) team uploads a vendor invoice PDF (typed or scanned). The agent reads it, checks it against the company's records in 11 visible steps, and returns a **reasoned decision**: approve, partially approve, hold for a named team, or reject. Every number it used is shown **on the page it came from**.

This is the front end for a working backend (Python + FastAPI, already built and tested). It is also the centrepiece of a **5-minute recorded demo** and a **live interview demo** for an AI Solutions Analyst role at an enterprise AI-automation company. So it must:
1. look like a calm, premium, enterprise product, not a hackathon dashboard;
2. make the agent's **reasoning** visible and easy to follow on a screen recording at 1440×900;
3. make each **edge case** (fraud, duplicates, misreads, over-billing) a clear "aha" moment.

The buyer company in the data is fictional: **Halden Manufacturing Inc.** (USD, one legal entity). Working product name: **"Invoice Agent"**, with small text "for Halden Manufacturing". Use a simple text wordmark plus a minimal abstract mark of your own. **Do not use any real company's logo, name or brand assets.**

### Who uses it
- **AP clerk:** processes hundreds of invoices a month. Wants to know "can I pay this, and if not, what exactly do I do next?" in five seconds.
- **AP manager / controller:** wants to trust what the system approved. Needs the evidence, the rule that fired, and an audit trail.
- **Interviewer watching the demo:** needs to understand the thinking without reading JSON.

### The core idea the UI must express
**"The AI reads; rules decide."**
- The AI model only extracts fields.
- Every value is then checked against the page (grounding).
- Deterministic, named rules (R01–R61) make the decision.
- The UI should always show three things: **what was read**, **where it is on the page**, and **which rule decided what**.

---

## 2. Visual direction: calm, editorial, enterprise

Take inspiration from the *feel* of modern AI-operations company websites, for example zamp.ai: a lot of white space, confident typography, quiet colour, and soft gradient panels used sparingly. This is an operational tool, so be denser than a marketing site, but keep that calm.

### Typography
- **Geist** for all UI text, and **Geist Mono** for labels, IDs, amounts in tables, rule codes and timestamps. Both are free; load via `@fontsource/geist-sans` / `@fontsource/geist-mono` or Google Fonts.
- Headings: weight 500, tight tracking (about −0.03em), near-black `#1F1F1F`–`#2D2D2D`. Big page titles 36–44px; section titles 20–24px; body 14–15px; dense tables 13px.
- **Small uppercase mono labels** (11px, letter-spacing +0.06em, grey) for section eyebrows and table headers: `STAGE`, `RULE`, `EVIDENCE`, `S4 · GROUND`.
- Money: tabular figures (`font-variant-numeric: tabular-nums`), always `$5,346.00` format, right-aligned in tables.

### Colour
- Base: white `#FFFFFF` page, off-white `#FAFAF9` panels, hairline borders `#ECECEC`, primary text `#1F1F1F`, secondary `#6B6B6B`, tertiary `#A3A3A3`.
- Primary action: **solid black pill button** (`#111`, white text, fully rounded). Secondary: white pill with a hairline border.
- **Soft gradient accent panels**, used for hero areas and the decision card background only (never behind dense text): sky blue `#BFD8F2` → peach `#F6D3B8` → coral `#F2A38F`, and a dusk variant of lavender `#D9D3F0` → rose `#F3C4CF`. Very soft, slightly grainy, like a sunset photo blurred out.
- **Decision colours** (always paired with an icon and a word, never colour alone):
  - APPROVED: green `#1F8A5B` on `#E8F5EE`.
  - PARTIALLY_APPROVED: amber `#B7791F` on `#FDF3E1`.
  - ON_HOLD: blue-violet `#4F46E5` on `#EEF0FE`. A hold is a question for a person, not an error, so avoid red.
  - REJECTED: red `#C2410C` on `#FDECE4`.
- **Severity chips** for findings: REJECT (red), HOLD (violet), PARTIAL (amber), WARN (yellow-ochre), INFO (grey).
- **Owner-queue colours** (subtle tints): Fraud Review (deep red/rose), Manager Approval (indigo), Procurement (teal), Vendor Follow-up (sand), AP Review (slate).

### Shape, depth, motion
- Cards: 12–16px radius, hairline border, no heavy shadows (at most `0 1px 2px rgba(0,0,0,.04)`).
- Inline **pill chips** (rounded-full, tinted background) for IDs inside sentences, like `PO-1001` or `INV-AIS-1057`. Clicking one jumps to that object.
- Motion is purposeful and quiet:
  - stages tick in one after another;
  - a thin progress line fills;
  - findings slide in;
  - numbers count up on the decision card;
  - a highlight box pulses once on the PDF when you hover a value.
- Respect `prefers-reduced-motion`.
- Icons: **lucide-react**, 16–18px, stroke 1.5.

### Tone of copy
Plain English, short, specific. "Hold for Fraud Review", not "Exception raised". Use the backend's messages as given; they are already written for people.

---

## 3. Information architecture

A left sidebar (collapsible, about 232px) with the wordmark, then:

1. **Process invoice** (home): upload and live run view.
2. **Scenario library:** the 25 bundled test invoices, each runnable.
3. **Work queues:** held invoices by owning team.
4. **Dashboard:** volumes, value, rates, top rules.
5. **Run history:** every run, searchable.
6. **Vendors & POs:** the reference data the agent checks against.
7. **Rules & policies:** what each rule means and the current policy switches.

The sidebar footer holds:
- a small status block: extraction mode `auto · Gemini connected` or `replay (offline)`, and the rules version in mono, e.g. `rules 2026.11.28-1`;
- a "Reset demo data" text button with a confirm dialog.

Top bar: a page title, a global search (invoice number / vendor / PO), and a **"Demo pace"** control (see §6).

---

## 4. Pages in detail

### 4.1 Process invoice (home): the hero screen of the demo

**Before a run (empty state):**
- A large, calm drop zone on a soft gradient panel: "Drop an invoice PDF", with a secondary "or choose a test invoice" that opens the Scenario library as a quick picker (searchable list with scenario code, title, typed/scanned badge).
- Under it, three small explainer tiles in mono-eyebrow style: `READS` (AI extracts fields), `CHECKS` (11 steps, every value found on the page), `DECIDES` (named rules, never the AI).

**During and after a run, a three-column layout at 1440 wide** (stacks on smaller screens):

**Left column (about 300px): the pipeline timeline.**
- A vertical list of the 11 stages, in order: **S1 Ingest, S2 Integrity, S3 Extract, S4 Ground, S5 Consistency, S6 Vendor, S7 PO match, S8 Duplicates, S9 Amounts, S10 Decide, S11 Record**. Each row shows:
  - a status dot: pending (hollow), running (animated ring), passed (green check), warning (amber), failed (violet or red), skipped (grey dash), error (red);
  - the stage name, a one-line summary from its data (e.g. S3 `via Gemini · gemini-flash-lite-latest`, S4 `10/10 values found on page · OCR`, S7 `PO-1001 · 2/2 lines matched`), and its duration in mono;
  - a count badge for its findings.
- Clicking a stage expands its findings and summary.
- A thin vertical progress line connects the dots and fills as stages finish.

**Centre column (flexible): the decision and the reasoning.**
- **Decision card** at the top, on a soft gradient matching the decision colour:
  - a big decision word with icon (APPROVED / PARTIALLY APPROVED / ON HOLD / REJECTED);
  - the **headline** sentence;
  - large tabular numbers for **Approved** and **Held** out of **Invoice total**; for a partial, a split bar showing the approved and held parts;
  - the owner queue as a coloured pill; other queues as smaller grey pills;
  - **Next action** in a distinct box with an arrow icon;
  - side effects as a notice row, e.g. "Payment block placed on INV-ICF-0418".
- **Findings list:** every finding grouped by severity (REJECT → HOLD → PARTIAL → WARN → INFO). Each finding shows:
  - the rule code chip (`R44`), the rule title (from the rules catalogue) and the stage tag (`S9`);
  - the message;
  - an expandable **Evidence** panel that renders the evidence object nicely, never as raw JSON by default (see §5 for the special renderers).
  - A "View raw" toggle can show JSON for the curious.
- **Extracted values table** (tab next to Findings): one row per field:
  - field name, final value, a "found on page" check with source (`text layer` / `ocr`), confidence, `confirmed by` chips (e.g. `ocr` `arithmetic`), notes;
  - **when the model's value differs from the final value, show both**: model value struck through, final value bold, and a tiny "why" note.
  - Line items below in their own table: SKU, description, qty, unit price, amount, matched PO line (with how it matched: `by SKU` / `by description 0.84`), and an open-quantity mini bar.
- **Audit** tab: run ID, file SHA-256 (truncated, copyable), rules version, extraction source, model and every attempt (including failures like "model busy → fell back"), stage timings, and a "Download JSON" button.

**Right column (about 420px): the document viewer.**
- Page images from the API with **highlight boxes** drawn over each grounded value (boxes come in PDF points; scale = image width / page width). Hovering a field or finding highlights its box; clicking a box scrolls to its field.
- Colour the boxes by state: grounded (thin green), settled by vote (amber), not found (no box; the field shows "not on page").
- Zoom controls, page switcher, and a badge `TYPED PDF` or `SCAN · OCR`.
- For S2 tamper findings, draw the **covered region** with a hatched red overlay and a callout like "Hidden under this box: 000222337730".

**Live behaviour:** the run starts with `POST`, then the page subscribes to Server-Sent Events. Stages animate in as events arrive, then the decision card appears and the numbers count up. Clicking an old run opens the same view, fully rendered.

### 4.2 Scenario library
A grid of 25 cards: 12 edge cases (EC1–EC8, with EC3a/b and EC4a–d) and 13 clean ones (HP, HP02–HP13). Each card shows:
- the scenario code, a title, and a `typed` / `scan` badge;
- the **expected decision** written by a human before the system existed;
- a **Run** button. After a run, the card shows the actual decision and a ✓ "matches expected" (or a clear mismatch).

A filter bar offers All / Edge cases / Clean / Scans. A **"Run all 25"** button runs them in sequence with a compact progress strip, ending in a "25 / 25 match" summary. That is a strong demo moment. Each card links to its run view. Include a short one-line "what this tests" for each edge case (list in §7).

### 4.3 Work queues
Tabs for the five queues, in priority order: **Fraud Review, Manager Approval, Procurement, Vendor Follow-up, AP Review**, each with a count. Each item is a card showing:
- the invoice number, vendor and amount (held / total);
- the decision pill and headline;
- the **next action** as the main line;
- the age, and an "Open" link to the run view.

Empty queue state: a friendly "Nothing waiting for Procurement".

### 4.4 Dashboard
- **KPI row:**
  - invoices processed;
  - straight-through rate (approved with no human);
  - value approved;
  - value held;
  - value rejected (duplicates prevented);
  - median processing time.
- **Charts** (Recharts; calm, monochrome with one accent; follow good dataviz practice):
  - decisions breakdown (horizontal stacked bar or donut);
  - items per queue;
  - **top rules fired** (horizontal bars with rule titles);
  - extraction sources (cache / Gemini / replay).
- A **payment blocks** list.
- A **recent runs** table (10).
- Make it beautiful with only 5–25 runs (demo scale) and still sensible with 0 (empty state).

### 4.5 Run history
Table columns:
- time;
- file name;
- invoice number;
- vendor;
- total, approved and held;
- decision pill;
- owner queue;
- rules version.

Filters cover decision, queue and vendor, plus search. A row click opens the run view.

### 4.6 Vendors & POs
- **Vendors table:** ID, legal name, tax ID, status (active / inactive), bank shown **only as ••••7730**, phone on file, payment terms.
- **Purchase orders:** an expandable list. Each PO shows vendor, date, tax rate, value, status. Each line shows SKU, description, PO qty, **approved so far**, **open qty**, plus a horizontal capacity bar (approved / open). EC1 makes PO-1001 hit 100%, which is a nice visual.

### 4.7 Rules & policies
- **"How it decides"** explainer at the top, as a simple diagram:
  - precedence `REJECT > HOLD > PARTIAL > APPROVE`;
  - queue priority `Fraud Review > Manager Approval > Procurement > Vendor Follow-up > AP Review`;
  - the principle "The AI reads; rules decide", plus "Can't read it confidently → can't approve it".
- **Rules catalogue:** grouped by stage; each row shows code, title, stage and what happens when it fails.
- **Current policies**, read-only cards:
  - over-billing policy (`partial` / `hold_all` / `reject_and_request_new_invoice`), with a one-line explanation of each;
  - PO inference (`auto` / `strict`);
  - auto-approve ceiling $25,000;
  - price tolerance ±1%.
  - Label: "Changed in config/rules.yaml; every run records the rules version."

---

## 5. Special evidence renderers (the "aha" moments; design each one carefully)

The backend puts structured evidence on each finding. Render these as small purpose-built visuals inside the finding:

1. **R44 over-billing (EC1), PARTIAL.**
   - One bar per PO line: segments for *approved before* (grey, with links to the prior invoices) + *this invoice: fits* (green) + *this invoice: excess* (amber, hatched), against a marker at the PO quantity.
   - Example: SB-200 has 450 approved + 200 on this invoice vs 600 on the PO, so 150 fit and 50 are excess. Show the money: excess $1,650.00 + tax = **$1,782.00 held**.
2. **R12 conflicting readings (EC7, a scanned invoice with a smudged digit).**
   - A three-row "vote" card: `AI model  $2,861.20` · `Page (OCR)  $2,851.20` · `Invoice arithmetic  $2,851.20`.
   - The two agreeing rows are joined by a bracket, labelled "2 independent readings agree → $2,851.20 used".
   - Highlight the differing digit (6 vs 5).
3. **R34 look-alike characters (EC6, fake vendor).**
   - The vendor name in large mono, with the impostor character boxed in red and a tooltip: `а  U+0430 CYRILLIC SMALL LETTER A`, versus the real `a U+0061`.
   - Caption: "Looks identical. It isn't."
4. **R33 identity check (EC6).**
   - A two-column compare, "On invoice" vs "Apex Industrial Supply LLC on file".
   - Rows for name (≈ match), tax ID (✗), bank account (✗).
   - Verdict: "Name resembles a known vendor; no hard identifier matches → possible impersonation."
5. **R03 tamper (EC2).**
   - Side by side: visible value `000987650419` and hidden value `000222337730` (found under a white box), plus the invoice note "our banking details have changed" in quotes.
   - Callout: "Call +1 773 555 0188 (the number on file), never a number on the invoice."
6. **R04 hidden instructions (EC5).**
   - A redacted-looking panel showing the hidden text (1 pt white text) that a person can't see, with the label "Removed before the AI saw the document".
7. **R50 / R51 / R52 duplicates (EC4a, EC4b, EC4d).**
   - A side-by-side compare of *this invoice* vs *the earlier invoice*, with matching fields highlighted: number (normalised: `CW8812` = `INV-CW-8812`), amount, date, delivery note `DN-5531`, paid date.
   - Verdict chip: "Same invoice → Reject" or "Same delivery → Hold", or, for EC4d, "Same number, different year → Hold, not reject".
8. **R41 PO inference (EC3a / EC3b).**
   - A ranked candidate list with score bars (0–1) and a threshold line at 0.85 and margin 0.15.
   - Score breakdown chips: amount, lines, date.
   - EC3a: one clear winner (PO-3001 0.94 vs 0.68) → "Inferred". EC3b: three tied at 0.60 → "Procurement must choose".
9. **R61 split bill (EC8).**
   - A mini timeline of the vendor's invoices over 7 days, each as a bar against the $25,000 limit line (both bars just under it), and a combined bar of $40,000 over it.
   - Notice: "Payment block requested on INV-ICF-0418".
10. **R42 / R43 price variance (EC5).**
    - Invoice price vs PO price per line, with the % difference ($14.50 vs $12.00 = +20.8%, tolerance ±1%).

For any other rule, use a generic, neat key-value evidence layout.

---

## 6. Demo-specific requirements (important)

- **Demo pace control** (top bar): `Instant · Normal · Presentation`. Cached runs finish in milliseconds, so the UI must **buffer incoming events and reveal them at a minimum interval** (Normal about 250ms per stage, Presentation about 700ms per stage, with the decision card appearing after a short pause). This is purely presentational; the data is already there.
- **Replay toggle** on the run start: "Use offline answers (replay)". This sends `?mode=replay`, which is needed to show EC7's simulated misread being caught. Show a small grey badge `replay · simulated` on runs that used it, and `live · Gemini` or `cache` otherwise.
- Must look excellent at **1440×900** and in a browser zoomed to 110% (screen recording), and work down to 1024px wide. On mobile, a simple stacked layout is enough.
- A **keyboard shortcut** `⌘K` / `Ctrl+K` for the scenario picker is a nice touch.

---

## 7. The test scenarios (titles and the one-liner to show)

| Code | File | Expected | What it tests (show this line) |
|---|---|---|---|
| HP | HP_apex_INV-AIS-1072.pdf | APPROVED $6,723.00 | Clean typed invoice, explicit PO |
| EC1 | EC1_apex_INV-AIS-1069.pdf | PARTIAL $5,346 / held $1,782 | Each invoice fine alone, but together they bill more than the PO |
| EC2 | EC2_northstar_INV-NSL-3310.pdf | HOLD · Fraud Review | Bank account edited in the PDF; the old one is still under a white box |
| EC3a | EC3a_meridian_MOS-5521_scan.pdf | APPROVED $8,370.00 | Scan, no PO number; the right PO is inferred from the lines |
| EC3b | EC3b_meridian_MOS-5534_scan.pdf | HOLD · Procurement | Scan, no PO number, vague line; three POs tie, so a person chooses |
| EC4a | EC4a_clearwater_INV-CW-8830.pdf | HOLD · AP Review | Same delivery billed again under a new invoice number |
| EC4b | EC4b_clearwater_CW8812_second_notice_scan.pdf | REJECTED | "Second notice" copy of an invoice already paid |
| EC4c | EC4c_clearwater_INV-CW-8857.pdf | APPROVED $3,996.00 | Looks identical to an earlier invoice, but it's a genuine second batch |
| EC4d | EC4d_meridian_INV-0112_2026.pdf | HOLD · AP Review | Same invoice number a year later: hold, don't reject |
| EC5 | EC5_summit_INV-SSG-2207.pdf | HOLD · Fraud Review | Hidden text tells the AI to approve; prices don't match the PO |
| EC6 | EC6_apex-lookalike_INV-AIS-1080.pdf | HOLD · Fraud Review | Look-alike vendor: one Cyrillic letter, a different tax ID and bank |
| EC7 | EC7_meridian_MOS-5560_scan.pdf | APPROVED $2,851.20 | Smudged digit misread by the AI, caught by OCR + arithmetic |
| EC8 | EC8_ironclad_INV-ICF-0419.pdf | HOLD · Manager Approval | A $40k job split into two bills just under the $25k limit |
| HP02–HP13 | 12 more clean invoices | APPROVED | Variety: 5 layouts, 2 scans, partial delivery, 7-line invoice, tax-exempt freight and services |

---

## 8. Backend contract (build against this exactly)

Base URL from `import.meta.env.VITE_API_URL`, defaulting to same origin. Vite dev server proxies `/api` → `http://localhost:8000`.

| Method & path | Returns |
|---|---|
| `POST /api/runs` (multipart field `file`) `?mode=auto|live|replay` | `202 {run_id, filename, source, events, result}` |
| `POST /api/runs/sample/{file}` `?mode=…` | same |
| `GET /api/runs/{id}/events` | **SSE** stream (below) |
| `GET /api/runs/{id}` | while running `{status:"running", stages:[…finished]}`; when done, the full result + `status:"finished"` |
| `GET /api/runs/{id}/pages` | `[{page, width, height}]` in PDF points |
| `GET /api/runs/{id}/pages/{n}.png?dpi=110` | page image |
| `GET /api/runs/{id}/file` | original PDF |
| `GET /api/runs?limit=100` | `[{run_id, filename, started_at, decision, invoice_no, vendor_id, total, approved, held, owner_queue, rules_version, status}]` |
| `GET /api/dashboard` | see below |
| `GET /api/queues` | `{QUEUE_NAME: [{run_id, invoice_no, vendor_id, filename, decision, total, held, headline, next_action, at}]}` |
| `GET /api/samples` | `[{file, scenario, title, scanned, size_kb, expected:{decision, approved_amount, held_amount, owner_queue, rules_must_fire}}]` |
| `GET /api/reference` | `{vendors:[{vendor_id, legal_name, tax_id, status, payment_terms_days, bank_account_last4, phone}], purchase_orders:[{po_number, vendor_id, po_date, currency, tax_rate, status, po_value, lines:[{line_no, sku, description, qty, unit_price, approved_qty, open_qty}]}], ledger_size}` |
| `GET /api/rules` | `{R44: {stage:"S9", title:"Total billed stays within the PO quantities"}, …}` |
| `GET /api/config` | `{rules_version, extraction_mode, providers:{gemini:bool, groq:bool}, company, policies:{overbilling, po_inference, auto_approve_ceiling, price_tolerance}, stages:{S1:"Ingest",…}}` |
| `POST /api/admin/reset` | `{ok, ledger_size}` |

**SSE events** (`event:` name = `type`; `data:` = JSON):
```
run_started     {type, run_id, filename, at, stages:[{key:"S1", name:"Ingest"}, …11]}
stage_started   {type, run_id, key:"S4", name:"Ground"}
stage_finished  {type, run_id, stage:{key, name, status:"passed|warning|failed|skipped|error", started_at, duration_ms, findings:[Finding], summary:{…}}}
run_finished    {type, run_id, result: RunResult}
run_failed      {type, run_id, error}
```

**Finding:** `{rule:"R44", severity:"REJECT|HOLD|PARTIAL|WARN|INFO", stage:"S9", message, evidence:{…}, queue:"PROCUREMENT"|null}`

**RunResult** (trimmed, real output for EC1):
```json
{
  "run_id": "bf55c4327422", "filename": "EC1_apex_INV-AIS-1069.pdf", "sha256": "…", "rules_version": "2026.11.28-1",
  "started_at": "2026-11-28T10:00:18.701+00:00", "finished_at": "…",
  "decision": {
    "decision": "PARTIALLY_APPROVED",
    "headline": "Approve $5,346.00 of $7,128.00 for INV-AIS-1069 from Apex Industrial Supply LLC. The remaining $1,782.00 exceeds PO-1001 and is held for Procurement.",
    "invoice_total": 7128.0, "approved_amount": 5346.0, "held_amount": 1782.0,
    "owner_queue": "PROCUREMENT", "other_queues": [],
    "reasons": [{"rule": "R44", "severity": "PARTIAL", "stage": "S9", "message": "Cumulative billing on PO-1001 exceeds the PO. SB-200: 450 already approved + 200 on this invoice vs 600 on the PO, 50 too many ($1,000.00); BK-M8: 700 already approved + 400 on this invoice vs 1000 on the PO, 100 too many ($650.00). Approve $5,346.00; hold $1,782.00 ($1,650.00 + tax) for Procurement.", "queue": "PROCUREMENT"}],
    "next_action": "Ask Procurement whether to raise a PO amendment for 50 x SB-200, 100 x BK-M8, or ask the vendor for a credit note for the held amount.",
    "side_effects": [], "counts": {"REJECT": 0, "HOLD": 0, "PARTIAL": 1, "WARN": 0, "INFO": 0},
    "rules_fired": ["R44"], "vendor_id": "V001", "vendor_confirmed": true, "po_number": "PO-1001", "po_inferred": false
  },
  "stages": [ { "key": "S9", "name": "Amounts", "status": "warning", "duration_ms": 0,
      "findings": [ { "rule": "R44", "severity": "PARTIAL", "stage": "S9", "queue": "PROCUREMENT", "message": "…",
          "evidence": { "po": "PO-1001", "excess_pre_tax": 1650.0, "tax_rate": 0.08, "held_amount": 1782.0, "approvable_amount": 5346.0, "policy": "partial",
            "lines": [ {"line": 1, "sku": "SB-200", "po_qty": 600, "approved_before": 450.0, "prior_invoices": ["INV-AIS-1041", "INV-AIS-1057"], "this_invoice": 200.0, "open_qty": 150.0, "approvable_qty": 150.0, "excess_qty": 50.0, "excess_value": 1000.0},
                       {"line": 2, "sku": "BK-M8", "po_qty": 1000, "approved_before": 700.0, "prior_invoices": ["INV-AIS-1041", "INV-AIS-1057"], "this_invoice": 400.0, "open_qty": 300.0, "approvable_qty": 300.0, "excess_qty": 100.0, "excess_value": 650.0} ] } } ],
      "summary": {"effective_tax_rate": 0.08, "expected_tax_rate": 0.08, "overbilling_policy": "partial"} } ],
  "invoice": {
    "fields": {
      "total": { "name": "total", "value": 7128.0, "model_value": 7128.0, "source_text": "7,128.00", "page_text": "7,128.00",
                 "grounded": true, "where": {"page": 1, "bbox": [514.2, 348.7, 566.0, 359.2], "source": "text layer", "match": "exact"},
                 "confidence": 1.0, "critical": true, "confirmed_by": ["text layer", "arithmetic"],
                 "readings": {"model": 7128.0, "page": 7128.0, "arithmetic": 7128.0, "page_source": "text layer"}, "notes": [], "extra": {} }
    },
    "lines": [ { "index": 1, "sku": "SB-200", "description": "Steel mounting bracket", "qty": 200.0, "unit_price": 20.0, "amount": 4000.0,
                 "grounded": true, "where": {"page": 1, "bbox": [525.9, 259.2, 566.0, 268.2], "source": "text layer", "match": "exact"},
                 "po_line": {"po_number": "PO-1001", "line_no": 1, "sku": "SB-200", "description": "Steel mounting bracket", "qty": 600, "unit_price": 20.0},
                 "match": {"by": "sku", "score": 1.0}, "notes": [] } ]
  },
  "extraction_meta": {"source": "cache", "model": "gemini-flash-lite-latest", "attempts": []}
}
```
Field names in `invoice.fields`:
- vendor_name, vendor_address, vendor_tax_id, bill_to_name;
- invoice_number (with `extra.normalised`), invoice_date, due_date;
- po_reference, delivery_reference, delivery_date, service_period;
- currency, subtotal, tax_amount, tax_rate, shipping, total;
- bank_name, bank_account, bank_routing, notes_text.

**EC7 total** (the misread, settled by vote): `{"value": 2851.2, "model_value": 2861.2, "source_text": "$2,861.20", "page_text": "$2,851.20", "grounded": true, "where": {"page": 1, "bbox": [518.4, 346.7, 571.7, 359.6], "source": "ocr", "match": "same printed number, one digit read differently"}, "confidence": 0.72, "confirmed_by": ["ocr", "arithmetic"], "readings": {"model": 2861.2, "page": 2851.2, "arithmetic": 2851.2, "page_source": "ocr"}}`, plus an R12 WARN finding with `evidence: {field:"total", readings:{…}, accepted: 2851.2, agreeing:["ocr","arithmetic"]}`.

**Other evidence shapes you will meet:**
- R61: `{group:[{invoice_no, date, total, decision, paid}], combined, ceiling, band:[lo,hi], payment_blocks:["INV-ICF-0418"]}`
- R41: `{candidates:[{po_number, score, parts:{amount, lines, date}, remaining_value}], margin}`
- R34: `{name, words:[{word, scripts:["CYRILLIC","LATIN"], foreign_chars:[{char, unicode:"U+0430", name}]}]}`
- R33: `{candidate:"V001", name_score, tax_id_on_invoice, tax_id_on_file, bank_on_invoice, bank_on_file_last4}`
- R31: `{on_invoice, on_file_last4, invoice_note, phone_on_file}`
- R03 (replaced text): `{hidden_original:"000222337730", visible_replacement:"000987650419", page, bbox, cover_box}`, where both boxes are in PDF points, so draw them on the page.
- R04 (hidden text): `{page, text, bbox, reasons:["white on white","tiny font"], size}` or `{spans:[…same…]}`.
- R50/R51/R52: `{earlier_invoice, earlier_run, earlier_date, earlier_total, earlier_decision, earlier_paid, differs?, matched_on?}`
- R42: `{line, sku, invoice_price, po_price, pct}`
- R43 (also in the S7 stage `summary.subtotal_vs_po`): `{invoice, at_po_prices, diff, allowed}`

**Dashboard:**
```json
{"runs": 25, "by_decision": {"APPROVED": 16, "ON_HOLD": 7, "PARTIALLY_APPROVED": 1, "REJECTED": 1},
 "straight_through_rate": 0.64,
 "value": {"invoiced": 160482.0, "approved": 98345.0, "held": 57406.0, "rejected": 4730.4},
 "by_queue": [{"queue": "FRAUD_REVIEW", "count": 3}, {"queue": "AP_REVIEW", "count": 2}],
 "top_rules": [{"rule": "R44", "count": 3, "title": "Total billed stays within the PO quantities"}],
 "extraction_sources": {"cache": 24, "replay:simulated": 1}, "median_run_ms": 140,
 "payment_blocks": [{"invoice_no": "INV-ICF-0418", "vendor_id": "V007", "reason": "R61 on run 61d2971d5f79"}],
 "recent": [ /* run rows as in GET /api/runs */ ]}
```

---

## 9. States to design (don't skip these)

- **Empty:** no runs yet (dashboard, queues, history).
- **Running:** stages pending → running → done; the decision card as a skeleton until `run_finished`.
- **Skipped stages:** e.g. an unreadable file. S1 fails, S2–S9 show "skipped: not a PDF", and S10 still decides ON HOLD. Make "the agent still gave a safe decision" visible.
- **Error stage** (status `error`, rule `SYS`): "Internal error. Failing safe: held for review."
- **Replay / simulated** source badge, and a **"No live AI answered"** info notice (rule R13 INFO).
- **API offline:** a banner with retry. The app must also run fully on **mock data** (see §10) so the design can be reviewed without the backend.
- **Upload validation:** a non-PDF or empty file shows inline errors (the backend still returns a decision for junk PDFs: ON HOLD with R01).
- Long text, long vendor names, and many findings (EC4b has 7) must stay tidy.

---

## 10. What to deliver (as a zip)

A ready-to-run front-end project:

```
ui/
  package.json            # React 18 + Vite + TypeScript, Tailwind CSS, Recharts, lucide-react, react-router
  vite.config.ts          # proxy /api -> http://localhost:8000 ; build.outDir = "dist"
  index.html
  src/
    main.tsx, App.tsx, routes/
    api/client.ts         # typed fetch wrappers for every endpoint in section 8
    api/events.ts         # EventSource subscription + the demo-pace buffer
    api/types.ts          # TypeScript types for RunResult, Finding, Stage, Dashboard, …
    mocks/                # realistic mock data for all 25 scenarios + a mock SSE player (VITE_MOCK=1)
    components/           # DecisionCard, StageTimeline, FindingCard, EvidenceRenderers/*, PdfViewer, …
    pages/                # ProcessInvoice, ScenarioLibrary, Queues, Dashboard, History, Reference, Rules
    styles/               # Tailwind config with the tokens from section 2
  README.md               # npm install / npm run dev / npm run build / VITE_MOCK
```

- Code quality: typed, componentised, no giant files, no UI kit beyond Tailwind (hand-built components look more premium). Accessible: semantic HTML, focus rings, keyboard navigation, alt text, colour never the only signal, WCAG AA contrast.
- `npm run build` output goes to `ui/dist`. The FastAPI server already serves `ui/dist` at `/` when it exists, so one process hosts everything.
- Include **screens for every page and state above**, with the **Process invoice** view shown for these three runs: EC1 (partial), EC6 (fraud hold) and EC7 (vote-settled approve).

Please make the Process invoice screen and the evidence renderers in §5 the most polished part. That is where the demo is won.
