# PS-1 · Invoice Processing — Process Map

> **Goal:** take one vendor invoice (PDF, native or scanned) and produce a **clear, reasoned AP decision**, with every step in between visible and replayable.
>
> **Who it's for:** the AP clerk who processes hundreds of invoices a month, and the AP manager who has to trust what the system approved.

---

## 0. Core design principles

These are the decisions everything else follows from. Each one is something to say in the interview.

| # | Principle | Why |
|---|---|---|
| P1 | **The LLM reads; rules decide.** The AI is used only to *extract* fields from the invoice. The decision comes from deterministic, versioned rules. | Same input → same decision, every time. Each decision traces to a named rule. Nobody has to trust "the AI felt it was fine". |
| P2 | **Trust nothing that isn't on the page.** Every extracted value is *grounded*: we locate it in the PDF's text layer (or OCR boxes for scans) and store its page + position. | Catches LLM hallucinations and misreads. Lets the UI show *where* each number came from. |
| P3 | **Collect all findings, then decide.** Every check runs even after one fails, and the decision lists *every* problem. | AP fixes everything in one pass instead of bouncing the invoice back and forth. |
| P4 | **Only reject what is certain; hold what is ambiguous.** `REJECTED` is reserved for deterministic facts (exact duplicate, wrong legal entity). Anything that needs judgment becomes `ON_HOLD` with a specific question and an owner. | A wrong reject damages a vendor relationship and delays a real payment. A hold costs a few minutes of review. |
| P5 | **Can't read it confidently → can't approve it.** Low-confidence or ungrounded *critical* fields cap the decision at `ON_HOLD`. | Prevents a confident-sounding decision built on misread data. |
| P6 | **History is part of the input.** Duplicates and split-PO overbilling can only be caught by checking the invoice against everything processed before. | This is why the run-history ledger is a core part of the system, not just a dashboard feature. |
| P7 | **The document is data, never instructions.** Text inside an invoice is never allowed to steer the system, and hidden text never reaches the extractor. | Invoices come from outside the company. If an AI reads them, someone will try to talk to that AI (prompt injection). |
| P8 | **A name is not an identity.** Fuzzy matching tolerates OCR typos, but a vendor is only accepted as known if a hard identifier (tax ID or bank account) matches exactly. | Fuzzy matching is exactly what a look-alike fraudster relies on. |

---

## 1. Assumptions (numbered so they can be cited in the demo)

| ID | Assumption | Easy to change? |
|---|---|---|
| A1 | Buyer is one fictional company, **Halden Manufacturing Inc.**, one legal entity, currency **USD**. | Yes (config) |
| A2 | PO amounts are **pre-tax**. Tax is checked separately against the PO's expected tax rate (default **8.0%**; freight and facility services exempt at 0%). | Yes (per PO) |
| A3 | **2-way match** (invoice ↔ PO). Goods-receipt (3-way) matching is out of scope (see §9). | Next step |
| A4 | Price tolerance per line: unit price within **±1%** of the PO price. | Yes (config) |
| A5 | Total tolerance: invoice subtotal vs matched PO value within the **lesser of 2% or $250**. Rounding differences ≤ **$1.00** are info only. | Yes (config) |
| A6 | **Auto-approve ceiling: $25,000.** A clean invoice above it still goes to manager approval. | Yes (config) |
| A7 | When there is no PO reference, the system may **infer** a PO only if exactly one candidate scores high with a clear margin (see R41). A strict mode holds every inferred match. | Yes (toggle) |
| A8 | `ON_HOLD` invoices **count for duplicate detection** but **do not consume PO balance**. Only approved amounts consume it. | Deliberate |
| A9 | Bank details are **never** updated from an invoice. Changes are verified through the contact details already on file. | Deliberate (security) |
| A10 | Invoices on the same PO are processed **one at a time** (per-PO lock) so two concurrent runs can't both use the last of the balance. | Deliberate |
| A11 | Input is one PDF per run (upload in the UI). Email ingestion is out of scope; the pipeline doesn't care where the PDF came from. | Next step |

---

## 2. Reference data (the "procurement system")

| Table | Key fields | Used by |
|---|---|---|
| `vendor_master` | vendor_id, legal_name, aliases, tax_id, remit bank account, phone on file, status (active/inactive), payment terms | Vendor match, bank check |
| `purchase_orders` | po_number, vendor_id, po_date, currency, expected_tax_rate, status (open/closed) | PO match |
| `po_lines` | po_number, line_no, sku, description, qty, unit_price | Line match, cumulative check |
| `invoice_ledger` | run_id, vendor_id, invoice_no (raw + normalised), invoice_date, po_number, delivery_reference, delivery_date / service_period, lines, subtotal, tax, total, file_sha256, decision, approved_amount, paid_date | Duplicates, cumulative billing, dashboard |

---

## 3. Pipeline at a glance

```mermaid
flowchart TD
    A[Upload invoice PDF] --> S1[S1 Ingest<br/>hash · pages · text layer?]
    S1 -->|has text layer| S3a[S3 Extract - native<br/>text + LLM structured output]
    S1 -->|image only| S3b[S3 Extract - scanned<br/>render page → vision LLM + OCR]
    S1 --> S2[S2 Integrity check<br/>overlays · hidden text · injected instructions]
    S3a --> S4[S4 Ground & normalise]
    S3b --> S4
    S2 --> S4
    S4 --> S5[S5 Internal consistency<br/>maths · required fields · dates]
    S5 --> S6[S6 Vendor match<br/>master · tax ID · bank]
    S6 --> S7[S7 PO match<br/>explicit or inferred · lines]
    S7 --> S8[S8 Duplicate check<br/>invoice no · delivery ref · PO room]
    S8 --> S9[S9 Amount checks<br/>tolerance · cumulative vs PO]
    S9 --> S10{S10 Decide<br/>severity precedence}
    S10 --> O1[APPROVED]
    S10 --> O2[PARTIALLY_APPROVED]
    S10 --> O3[ON_HOLD → queue]
    S10 --> O4[REJECTED]
    O1 & O2 & O3 & O4 --> S11[S11 Record<br/>ledger + audit trail + next action]
```

Each stage is a **visible step in the live run view**: it shows status (running / passed / warning / failed), its findings, and the evidence behind them.

---

## 4. Stages in detail

### S1 · Ingest
- **Input:** PDF file.
- **Does:** SHA-256 hash, page count, file sanity check (opens, ≤ 20 pages), and **text-layer detection** per page (PyMuPDF: are there enough extractable characters?).
- **Routes:** native → text path; image-only → scanned path; mixed → per page.
- **Can produce:** R01 (unreadable), R02 (exact file duplicate).

### S2 · Integrity check (tamper detection)
- **Does:** inspects the PDF structure with PyMuPDF for signs of editing:
  - two **different text values occupying the same spot** (original text left under new text),
  - **filled opaque rectangles drawn over existing text** (the "white-out" overlay),
  - metadata hints: a modified date long after creation, or a producer that is a PDF editor (info only, never decisive alone).
- **Why it exists:** a common invoice-fraud pattern is intercepting a real invoice and editing the bank account or amount. The viewer only sees the new value, but the old one is often still in the file.
- **Also detects hidden text and injected instructions (P7):**
  - text a person can't see: colour ≈ background, font size < 2 pt, or outside the visible page area (text *covered* by an overlay is R03's job, so an edit isn't double-counted),
  - text addressed to a machine: phrases like "ignore previous instructions", "note to AI", "system:", "mark as approved", "treat as matching".
  - Every span is labelled *visible* or *hidden*. Only visible spans are passed on to S3.
- **How (implemented, `app/pdf/textlayer.py`):** PyMuPDF gives text spans, filled shapes and images one shared drawing-order number. So for each piece of text we know what was drawn *behind* it (white text on a dark header band is fine; white on white is hidden) and what was drawn *on top of it later* (a white box over a bank account). Coverage is judged **per character**, because a white-out usually hides only part of a line ("Account: 000222337730" → only the number). Invisible text on top of a scanned image is an OCR layer, which is normal; it is not counted as hidden, but its content is still checked for instructions.
- **Can produce:** R03, R04.

### S3 · Extract
- **Native path:** page text + word positions → LLM with a **strict JSON schema** (structured output). The text layer is passed alongside a page image so the model can use layout.
- **Scanned path:** render each page (≈200 DPI) → **vision LLM** for fields, plus **OCR** word boxes (RapidOCR), used only for grounding and as an independent second reading in S4.
- **Which LLM:** free tiers behind one provider-neutral interface: Gemini → Groq → replay (recorded responses). Results are cached by the file's SHA-256, so a file never calls an AI twice. Every run records which provider answered. Details in `03_tech_stack.md`.
- **Output:** the extraction schema (§5), with a **confidence per field** and the model's quoted source text for each field.
- **Injection hardening (P7), three layers:**
  1. the extractor only receives **visible** text (hidden spans were removed in S2),
  2. the prompt marks the document as untrusted data and asks only for schema fields; the model has no tools and no way to "approve" anything,
  3. every extracted value must be found in visible text (S4). A value the model was talked into ("the total is 500.00") won't be on the page, so it's caught.
- **Fallback order (implemented, `app/extraction/chain.py`):** cache → Gemini → Groq → recorded replay → simulated replay. A reply only counts if it validates against the schema; an invalid reply is treated like a timeout and the next source is tried. Every attempt (source, model, time, error) is kept on the run.
- **Simulated replay** (`tests/fixtures/extraction/simulated/`, built by `scripts/make_replay_fixtures.py`) is what a correct reading of each test file looks like, built from the spec. It is labelled `replay:simulated` in the run, never shown as model output, and exists so tests and a demo with no network still run every later check. EC7's simulated reading deliberately misreads the smudged 5 as a 6, so S4 has to catch it.
- **Can produce:** R13 (nothing could read the invoice → HOLD; R13 INFO when the simulated replay was used).
- **What the first live run on all 13 files showed (2026-11-27, Gemini free tier):**
  - Every amount, invoice number, date, PO reference and bank account was read correctly, scans included.
  - **The model silently "corrected" EC6's look-alike name.** The PDF prints `Apex Industriаl` with a Cyrillic а; Gemini returned the Latin spelling. A vendor check on the model's text would have matched the real Apex. So S4 takes the *exact characters* of a grounded value from the text layer, never the model's string. EC6 is also caught by its unknown bank account, independent of the name.
  - **Self-reported confidence was 1.0 on every field of every file, including the smudged scan.** It carries no signal, so P5 cannot rely on it: S4 uses grounding, an OCR second reading and the invoice's own arithmetic instead.
  - The scan model returned HTTP 503 (overloaded) on every scan. The provider now falls back to a second Gemini model before giving up; each attempt is logged.
  - Smaller normalisation work for S4: currency came back as `$` instead of `USD`; on two templates, bill-to included the address lines and the SKU stayed inside the description ("Desc (SKU)").
  - EC7: the live model read the smudged total correctly. The regression test keeps the simulated misread (2,861.20) so the arithmetic check stays tested; `scripts/record_fixtures.py` never overwrites it.
- **Second live run, the 12 extra clean invoices HP02–HP13 (2026-11-28):** all read correctly, every critical value grounded, all approved in full. On both scans the vision model was busy (HTTP 503 / timeout) and the fallback model answered. 24 of 25 files now replay a real recorded model answer; only EC7 keeps its deliberate simulated misread. Because the live model reads EC7 correctly, the demo shows the misread being caught by running EC7 with `?mode=replay` (API) or `--mode replay` (CLI); the run labels the source `replay:simulated`.

### S4 · Ground & normalise
- **Grounding:** for each critical field, find the value in the page's words (fuzzy for OCR). Store page + bbox. Not found → field marked *ungrounded*.
- **Normalise:**
  - amounts: locale-aware (`1.234,56` vs `1,234.56`), currency symbols, negatives in parentheses,
  - dates: multiple formats; ambiguous `03/04/2026` is resolved by vendor locale, otherwise flagged,
  - invoice numbers: uppercase, strip `INV`/`#`/`No.` prefixes, punctuation, spaces, leading zeros (`INV-0042`, `INV 42`, `#42` → `42`),
  - vendor names: strip legal suffixes (`LLC`, `Inc.`, `Co.`), punctuation, case. Look-alike characters are mapped to a "skeleton" for comparison (Cyrillic `а` → `a`, `l` → `I`), but the **original** characters are kept so S6 can flag them.
- **Reconcile conflicting readings (scans especially):** for each critical amount, collect independent readings: vision model, OCR, and the value implied by the invoice's own arithmetic (Σ lines → subtotal; subtotal + tax + shipping → total). If they disagree, a value is accepted only when **at least two independent sources agree**. The disagreement is logged either way. No agreement → R12.
- **Can produce:** R11, R12.
- **How (implemented, `app/pipeline/s4_ground.py`, `app/pdf/pagetext.py`, `app/pdf/ocr.py`):**
  - The page text is the *visible* text-layer spans (native pages) plus **RapidOCR** boxes (scanned pages, run locally, cached by file hash). Hidden and covered text is never in it, so a value that exists only in hidden text is ungrounded.
  - Search runs on a folded copy (letters and digits only, case folded, look-alikes mapped), so `Invoice number: MOS-5560`, OCR's `Invoicenumber:MOS-5560` and the model's `MOS-5560` line up. Each folded character remembers where it came from, so a match returns the page, the box and **the page's original characters**.
  - When those characters differ from the model's but only by look-alikes, the page wins. That is how EC6's Cyrillic `а` survives the model's "correction" and reaches S6. Spacing or case differences (OCR drops spaces) keep the model's tidy string.
  - A quote from the model only grounds a value if it contains that value. A model that returns `PO-2001` while quoting `PO-1002` is ungrounded, not silently corrected.
  - **Amounts get three readings:** the model, the page at the spot the model read (an exact number, or one whose digits differ in exactly one place = the same print read differently), and the invoice's own arithmetic (Σ lines → subtotal, subtotal × rate → tax, subtotal + tax + shipping → total). EC7: the model 2,861.20, OCR 2,851.20, arithmetic 2,851.20. Two agree, so 2,851.20 is used (R12 WARN).
  - **R11 uses grounding, not the model's confidence alone.** A critical value must be on the page. A confidence below 0.80 is accepted only if two independent readings confirm the value. Live confidence was always 1.0 (§S3), so it cannot be the gate.
  - **Normalising:** bill-to and vendor name keep only the first line; `$` → USD (a missing currency is assumed USD per A1, with a note); SKU taken out of `Description (SKU)`; the date is parsed from the *printed* text, not the model's ISO string (ambiguous numeric dates follow the vendor locale and are noted).

### S5 · Internal consistency
Is the invoice consistent with itself, before comparing it to anything else? Line maths, subtotal, tax, total, required fields, dates, bill-to entity. → R10, R20–R22, R24, R26. (R23 tax rate needs the PO, so it runs in S9; R25 currency runs in S7.)
- A bill-to that is clearly another company (similarity < 60%) is the only REJECT here. A partial match holds for a person (P4), and so does a missing bill-to.

### S6 · Vendor match
Match against `vendor_master` by tax ID first (exact), then by normalised name / aliases (fuzzy). Check status, tax ID consistency and **remit-to bank account**.

**Identity rule (P8):** a fuzzy name match is only a *candidate*. The invoice is linked to that vendor only if the tax ID **or** bank account also matches exactly. A name that resembles a known vendor while both hard identifiers differ is treated as a possible impersonation, never as "probably the same vendor". The vendor name is also checked for **mixed scripts** (e.g. Latin + Cyrillic in one word), which never happens in a genuine company name.

→ R30–R34.

- **How (implemented):** link by tax ID, then bank account, exact. If the tax ID belongs to one vendor and the account to another → R31. A linked vendor whose account differs → R31, and if the invoice's own note says the bank details changed, the message says that this is the classic wording of payment-redirection fraud and names the phone number **on file** to call (A9).
- With no hard match, a name match (≥ 88%) is only a candidate. If the invoice prints a tax ID or account that doesn't match → R33 FRAUD_REVIEW. If it prints neither → R33 VENDOR_FOLLOWUP: unconfirmed, not evidence of fraud. PO and duplicate checks still run against the candidate so the reviewer sees the whole picture, and the headline names the vendor *as printed* with "(identity not confirmed)", never as the master record it resembles.

### S7 · PO match
- **Explicit PO reference:** look it up; must exist, belong to this vendor and be open.
- **No PO reference:** candidate search across the vendor's open POs with a scoring model (R41).
- **Line matching:** each invoice line is mapped to a PO line by SKU (exact) or description similarity (fuzzy token match; semantic similarity as tie-break, with its score logged). Unit price is checked against tolerance.
- → R40–R43, R25.
- **How (implemented):** R43 compares the subtotal with the *same quantities at PO prices* (Σ invoice qty × PO price), so a partial delivery (HP07: 8 of 20 cabinets) passes, and a price change shows up as money (EC5: $750 over an allowed $156).
- **Inferred PO scores on the test data:** EC3a, PO-3001 0.94 vs PO-3002 0.68 → inferred (INFO). EC3b, PO-3003, PO-3004 and PO-3009 all at 0.60 → R41 HOLD with the ranked list. `po_match.inference: strict` holds every inferred PO.

### S8 · Duplicate check
The question is **"is this invoice billing a delivery we've already been billed for?"**, not "does it look like an earlier invoice?". Amount, items and PO describe *what* was ordered. A legitimate split delivery (several batches billed separately) looks exactly like a duplicate on those fields. So similarity alone is never treated as evidence.

- **Exact (R50):** same vendor + same normalised invoice number already in the ledger.
- **Same delivery (R51):** same **delivery reference** (delivery note, shipment, BOL or load number) or the same **service period** as an earlier invoice from this vendor. This is the fingerprint of the physical delivery.
- **Look-alike** = same vendor + same total (±$1) + identical line items (SKU and qty). A look-alike is only a *trigger* to check further:
  - PO has **no room** left for another batch → R52 (a legitimate extra batch can't exist without a PO amendment)
  - **no delivery reference** on either invoice, PO has room → R53 (light hold: "confirm this is a separate delivery")
  - **different** delivery reference and PO has room → passes, with an INFO note naming the similar invoice
- Checks *all* ledger entries, including ones on hold (A8).
- **Limit, stated openly:** the invoice alone can't *prove* two invoices are for the same delivery. Only a goods-receipt record can (3-way match, §9). That's why look-alikes are held for a person and never auto-rejected.
- **Safety net:** if a duplicate passes while the PO still has room, it uses up room meant for a real batch. When the real last batch arrives, the cumulative check (R44) flags the overbilling.

### S9 · Amount checks
- Invoice subtotal vs matched PO lines (tolerance, A5).
- **Cumulative check:** quantity and value already approved against this PO + this invoice ≤ PO. Any overage is calculated **per line** (R44).
- **Split-to-avoid-approval check (R61):** looks at this vendor's recent invoices (7 days). Two or more invoices each just under the auto-approve ceiling (between 75% and 100% of it) that together exceed it → manager approval. If an earlier invoice in the group is approved but not yet paid, the system also **requests a payment block** on it.

- **Over-billing policy (R44), a switch in `config/rules.yaml`:** `partial` (default: pay what fits, hold the excess for Procurement; standard "short-pay"), `hold_all`, or `reject_and_request_new_invoice` (for companies or ERPs that never pay part of an invoice). R44 stays PARTIAL even when nothing fits. S10 then holds the invoice for Procurement, unless a more specific hold already owns it. EC4a: the whole invoice is over PO-4001, but the real problem is "same delivery billed twice" (AP review), not a PO amendment.

### S10 · Decide
Applies the precedence model in §7 to the full list of findings.

### S11 · Record
- Writes the run to `invoice_ledger` (only the approved portion consumes PO balance).
- Stores the full **audit trail**: stage timings, extraction output, grounding, every finding, rule-set version, decision.
- Produces the **decision record** (§8) and a **next action** (e.g. a drafted message to the vendor asking for a missing invoice number, or a fraud-review ticket).
- **How (implemented, `app/db.py`):** one SQLite file (`data/runtime/invoices.db`, stdlib, nothing to install), seeded with the history and resettable for a fresh demo. A partial records the approved quantity per line. A hold records 0 but still counts for duplicates (A8). Nothing is written for an unreadable file or an exact file re-send. The full run (every stage, finding and grounded value) is saved as JSON for the run view and the audit trail.
- **A10 as built:** S8–S11 run under one lock (read history → decide → write as one step). That is stricter than a per-PO lock, because duplicate and split-bill checks span POs. Extraction (the slow part) runs outside the lock.
- **Fail-safe:** if anything crashes, the run still ends in S10/S11 with ON_HOLD. A bug can never approve an invoice.

---

## 5. Extraction schema

| Field | Critical? | Notes |
|---|---|---|
| vendor_name, vendor_address | ✔ name | |
| vendor_tax_id | | EIN / VAT / GSTIN as printed |
| bill_to_name | ✔ | Must be our entity |
| invoice_number | ✔ | Raw + normalised |
| invoice_date, due_date | ✔ invoice_date | |
| po_reference | ✔ if present | Can be missing or implied (e.g. "as per order") |
| delivery_reference | ✔ if present | Delivery note / shipment / BOL / load number. Used for duplicate detection |
| delivery_date or service_period | | e.g. "delivered 2026-10-02", "freight services October 2026" |
| currency | ✔ | |
| line_items[] | ✔ | sku?, description, qty, unit_price, amount |
| subtotal, tax_amount, tax_rate, shipping | ✔ subtotal, tax | Tax may be separate or included in prices |
| total | ✔ | |
| remit_to_bank (account, routing/IBAN) | ✔ | Compared with the vendor master |
| notes_text | | Free text such as "our banking details have changed" |
| per-field `confidence`, `source_text`, `page` | | From the extractor; bbox added in S4 |

---

## 6. Rules catalogue

**Severity levels:** `REJECT` (certain, invoice cannot be paid) · `HOLD` (needs a human, with a named queue) · `PARTIAL` (part can be paid) · `WARN` (logged, doesn't block) · `INFO`.

| Rule | Check | Fails → | Queue |
|---|---|---|---|
| R01 | File opens, is a PDF, ≤ 20 pages | HOLD | AP_REVIEW (ask for a resend) |
| R02 | File SHA-256 not seen before | REJECT | — |
| R03 | No tamper signals (overlapping different text, overlays on text) | HOLD | FRAUD_REVIEW |
| R04 | No hidden text containing instructions or field values (invisible colour, < 2 pt, off-page), and no instruction-like text aimed at a machine | HOLD | FRAUD_REVIEW |
| R13 | Some source could extract the invoice (live AI, cache or replay) | HOLD | AP_REVIEW (key it in by hand) |
| R10 | Required fields present (vendor, invoice no, date, total, lines or subtotal) | HOLD | VENDOR_FOLLOWUP |
| R11 | Critical fields confidence ≥ 0.80 **and** grounded in **visible** text on the page | HOLD | AP_REVIEW (verify by eye) |
| R12 | Conflicting readings of a critical amount are settled by ≥ 2 independent sources (vision, OCR, arithmetic). Settled → WARN with both readings logged | HOLD if unsettled | AP_REVIEW (verify by eye) |
| R20 | Σ line amounts = subtotal (±$0.05 per line) | HOLD | AP_REVIEW |
| R21 | qty × unit price = line amount (±$0.01) | WARN → HOLD if > $1 | AP_REVIEW |
| R22 | subtotal + tax + shipping = total (±$1.00) | HOLD | AP_REVIEW |
| R23 | Tax rate = PO expected rate (±0.1 pp). If there's no tax line, test the "tax already included" hypothesis before failing | WARN / HOLD | AP_REVIEW |
| R24 | Invoice date not in the future, not > 365 days old; due date ≥ invoice date | HOLD | AP_REVIEW |
| R25 | Currency = PO currency | HOLD | PROCUREMENT |
| R26 | Bill-to = Halden Manufacturing Inc. (or a known alias) | REJECT | — |
| R30 | Vendor found in master and active | HOLD | PROCUREMENT |
| R31 | Remit-to bank account = vendor master | HOLD | FRAUD_REVIEW |
| R32 | Vendor tax ID on invoice = master | HOLD | FRAUD_REVIEW |
| R33 | A fuzzy name match is confirmed by an exact tax ID **or** bank account match. If the name resembles a known vendor but neither matches → possible impersonation | HOLD | FRAUD_REVIEW |
| R34 | Vendor name uses a single script (no Latin/Cyrillic/Greek look-alike mixing) | HOLD | FRAUD_REVIEW |
| R40 | PO exists, belongs to vendor, is open | HOLD | PROCUREMENT |
| R41 | No PO ref → exactly one candidate with score ≥ 0.85 **and** margin ≥ 0.15 over the next best | HOLD (ranked candidates attached) | PROCUREMENT |
| R42 | Every invoice line maps to a PO line; unit price within ±1% | HOLD | PROCUREMENT |
| R43 | Subtotal vs matched PO value within lesser of 2% / $250 | HOLD (WARN if within) | PROCUREMENT |
| R44 | Cumulative approved qty/value + this invoice ≤ PO, per line | PARTIAL (overage held) | PROCUREMENT |
| R50 | Normalised (vendor, invoice no) not in ledger. Same number + same amount + **same invoice date** → REJECT. Same number but a different amount or date → HOLD and link the two (corrected invoice, or a vendor whose numbering restarts each year) | REJECT / HOLD | AP_REVIEW |
| R51 | Delivery reference / service period not already billed by this vendor | HOLD | AP_REVIEW |
| R52 | Not a look-alike of an earlier invoice on a PO that has no room left | HOLD (outranks R44's PARTIAL) | AP_REVIEW |
| R53 | Not a look-alike with no delivery reference on either invoice | HOLD (light: "confirm separate delivery") | AP_REVIEW |
| R60 | Total ≤ auto-approve ceiling ($25,000) | HOLD | MANAGER_APPROVAL |
| R61 | Not part of a same-vendor group (within 7 days) of invoices each at 75–100% of the ceiling that together exceed it | HOLD (+ payment block on approved-but-unpaid members) | MANAGER_APPROVAL |

**PO candidate score (R41)**, computed only across the vendor's open POs:
`0.4 × amount fit (invoice subtotal vs remaining PO balance) + 0.4 × line-item similarity + 0.2 × date plausibility (after PO date, within validity)`

**Duplicate decision table (R50–R53)**, compared only against earlier invoices from the same vendor:

| Situation | Outcome |
|---|---|
| Same normalised invoice number + same amount + same invoice date | `REJECTED` (R50) |
| Same normalised invoice number, different amount **or** date | `ON_HOLD` (R50, linked to the earlier invoice: a correction, or numbering that restarts each year) |
| Same delivery reference or service period | `ON_HOLD` (R51, likely duplicate; both invoices shown side by side) |
| Look-alike, PO has no room left | `ON_HOLD` (R52) |
| Look-alike, no delivery reference on either, PO has room | `ON_HOLD` light (R53, one-click confirm) |
| Look-alike, different delivery reference, PO has room | passes, INFO: "similar to INV-X; treated as a separate delivery (DN-…)" |

> **Why there is no similarity score:** an earlier version scored invoices on same amount / items / PO / dates. That's exactly what a legitimate split delivery looks like, so it would have flagged every normal second batch. Delivery-level evidence plus PO room separates the two cases.
>
> **Why R50 also checks the invoice date:** many small vendors restart their numbering each January. A monthly fee can then produce `INV-0112` with the same amount in two different years. "Same number + same amount → reject" would have rejected a legitimate invoice. A true re-send (e.g. a "second notice" copy) keeps the original invoice date, so the date separates the two.

---

## 7. Decision model

1. Run **every** stage; collect all findings (P3).
2. Apply precedence: **`REJECT` > `HOLD` > `PARTIAL` > `APPROVE`.**
   - So a suspected duplicate (HOLD) **beats** partial approval. If the invoice might already have been paid, we pay *nothing* until a human looks.
   - A fraud signal can never be "outvoted" by a perfect PO match.
3. **Confidence gate (P5):** if any critical field failed R11, the best possible outcome is `ON_HOLD`.
4. If several HOLDs fire, the **highest-priority queue owns the invoice**, and the others are listed:
   `FRAUD_REVIEW > MANAGER_APPROVAL > PROCUREMENT > VENDOR_FOLLOWUP > AP_REVIEW`.
5. `PARTIALLY_APPROVED` → approve up to the remaining PO balance per line (with proportional tax) and hold the overage. If nothing is approvable, the invoice is `ON_HOLD` for Procurement instead.

| Outcome | Meaning | Money moves? |
|---|---|---|
| `APPROVED` | All checks pass (WARN/INFO allowed) | Full amount |
| `PARTIALLY_APPROVED` | Valid, but part exceeds the PO | Approved portion only |
| `ON_HOLD` | Needs a human, with a specific question + owner queue | Nothing |
| `REJECTED` | Certain it must not be paid (duplicate, wrong entity) | Nothing; vendor told why |

---

## 8. Output: the decision record

```json
{
  "run_id": "run_0042",
  "decision": "PARTIALLY_APPROVED",
  "headline": "Approve $5,346.00 of $7,128.00. The remaining $1,782.00 exceeds PO-1001.",
  "approved_amount": 5346.00,
  "held_amount": 1782.00,
  "owner_queue": "PROCUREMENT",
  "findings": [
    {
      "rule": "R44", "severity": "PARTIAL", "stage": "S9",
      "message": "Line 1 (SB-200): 650 billed across 3 invoices vs 600 on PO. Overage: 50 units ($1,000.00).",
      "evidence": { "expected": 600, "found": 650, "prior_invoices": ["INV-AIS-1041", "INV-AIS-1057"] }
    }
  ],
  "next_action": "Ask procurement whether to raise a PO amendment for 50 × SB-200 and 100 × BK-M8, or ask the vendor for a credit note.",
  "extracted": { "...": "fields with confidence, page, bbox" },
  "rule_set_version": "2026.11.26-1"
}
```

The **headline** and **messages** are generated from templates using the findings (deterministic). The LLM doesn't write the explanation, so the explanation can't contradict the decision.

---

## 9. Deliberately out of scope (and what I'd build next)

| Not built | Why not now | Next step |
|---|---|---|
| 3-way match with goods receipts | Adds a third dataset; delivery references + PO room cover most of the risk for the demo | `goods_receipts` table; R45 "billed qty ≤ received qty". This is the only real **proof** that two look-alike invoices are separate deliveries, so look-alike holds could then be resolved automatically |
| Email ingestion | Pipeline doesn't depend on the source | Mailbox watcher → same pipeline |
| Approval hierarchy by amount/department | One ceiling (A6) shows the concept | Approval matrix config |
| Multi-currency + FX | One currency keeps the matching logic clear | FX rates at invoice date |
| Hold resolution workflow | Decisions first, then actions | Reviewer "release / reject with note" → audit trail |
| Learning vendor layouts | LLM extraction already handles format variety | Cache per-vendor field hints to cut cost |
