import type { Stage } from "../../api/types";
import { DECISION, money, pct, sourceLabel } from "../../lib/format";

/** One line under each stage name, written from the stage's own summary. */
export function stageLine(s: Stage): string {
  const m = s.summary ?? {};
  if (s.status === "pending") return "Waiting";
  if (s.status === "running") return RUNNING[s.key] ?? "Working…";
  if (s.status === "skipped") return m.reason ? `Skipped: ${m.reason}` : "Skipped: nothing to check";
  if (s.status === "error") return "Internal error. Failing safe: held for review";
  const found = s.findings.find((f) => f.severity !== "INFO");
  // Short label per rule for the timeline; the full message is in the findings list.
  const first = found && { ...found, message: SHORT[found.rule] ?? (found.message.length > 80 ? `${found.message.slice(0, 78)}…` : found.message) };
  switch (s.key) {
    case "S1": return m.pages ? `${m.kind === "scanned" ? "Scan" : "PDF"} · ${m.pages} page${m.pages > 1 ? "s" : ""} · ${Math.round(m.size_kb)} KB` : first?.message ?? "File checked";
    case "S2": {
      if (first) return first.rule === "R03" ? "Text painted over and replaced" : first.rule === "R04" ? "Hidden text aimed at the AI" : first.message;
      return m.hidden_spans || m.covered_spans ? `${m.hidden_spans} hidden · ${m.covered_spans} covered spans` : "No hidden text, covers or edits";
    }
    case "S3": return m.source ? `via ${sourceLabel(m.source)}${m.model ? ` · ${m.model}` : ""}` : first?.message ?? "No extraction";
    case "S4": {
      const votes = (m.normalisations ?? []).filter((n: string) => n.includes("settled")).length;
      return `${m.critical_grounded ?? "?"} critical values on page · ${m.text_source ?? "text"}${votes ? ` · ${votes} settled by vote` : ""}`;
    }
    case "S5": {
      if (first) return first.message;
      const r22 = m.checks?.R22 as string | undefined;
      return r22 ? `Adds up: ${r22.split(" vs ")[0]}` : "Fields, lines and totals consistent";
    }
    case "S6":
      if (m.confirmed) return `${m.vendor_id} · ${m.legal_name}`;
      return m.name_candidate ? `Looks like ${m.legal_name ?? m.name_candidate}; identity not confirmed` : "Vendor not found";
    case "S7": {
      if (!m.po_number) return first ? first.message : "No PO";
      const lines = (m.lines ?? []) as any[];
      const matched = lines.filter((l) => l.po_line).length;
      return `${m.po_number}${m.inferred ? " (inferred)" : ""} · ${matched}/${lines.length} lines matched`;
    }
    case "S8": return first ? first.message : `No match among ${m.compared_with ?? 0} earlier invoices from this vendor`;
    case "S9":
      if (m.held?.amount) return `Billed past the PO · ${money(m.held.amount)} held`;
      if (first) return first.message;
      return m.effective_tax_rate != null ? `Tax ${pct(m.effective_tax_rate)} as on the PO · within limits` : "Within limits";
    case "S10": return m.decision ? `${DECISION[m.decision as keyof typeof DECISION]?.label ?? m.decision}${m.owner_queue ? ` · ${m.owner_queue.replace(/_/g, " ").toLowerCase()}` : ""}` : "Decided";
    case "S11": return m.ledger ?? (m.skipped ?? "Recorded");
  }
  return first?.message ?? "Done";
}

const SHORT: Record<string, string> = {
  R01: "File can't be read as an invoice PDF", R02: "This exact file was already processed",
  R10: "Required fields missing", R11: "A critical value is not on the page", R12: "Conflicting readings",
  R13: "No AI answer: nothing extracted", R20: "Lines don't add up to the subtotal", R21: "Qty x price doesn't match a line",
  R22: "Subtotal + tax doesn't equal the total", R23: "Tax rate differs from the PO", R24: "Implausible dates",
  R25: "Currency differs from the PO", R26: "Billed to another company", R30: "Unknown or inactive vendor",
  R31: "Bank account differs from the vendor file", R32: "Tax ID differs from the vendor file",
  R33: "Identity not confirmed (name only)", R34: "Look-alike letters in the vendor name",
  R40: "PO missing, closed or another vendor's", R41: "No PO printed; no clear match",
  R42: "Price above the PO", R43: "Subtotal off from PO prices", R50: "Invoice number already used",
  R51: "Delivery already billed", R52: "Look-alike of a paid invoice", R53: "Look-alike with no delivery reference",
  R60: "Above the auto-approve limit", R61: "Split bill just under the limit",
};

const RUNNING: Record<string, string> = {
  S1: "Opening the file…", S2: "Looking for hidden or covered text…", S3: "Reading the invoice…",
  S4: "Finding every value on the page…", S5: "Checking lines + tax = total…", S6: "Matching the vendor by tax ID and bank…",
  S7: "Matching lines to the PO…", S8: "Comparing with earlier invoices…", S9: "Checking PO balance and limits…",
  S10: "Applying precedence…", S11: "Writing to the ledger…",
};

/** A few key facts for the expanded stage row. */
export function stageFacts(s: Stage): [string, string][] {
  const m = s.summary ?? {};
  const out: [string, string][] = [];
  const add = (k: string, v: unknown) => { if (v !== undefined && v !== null && v !== "") out.push([k, String(v)]); };
  switch (s.key) {
    case "S1": add("Kind", m.kind); add("Pages", m.pages); add("Producer", m.producer); break;
    case "S2": add("Visible spans", m.visible_spans); add("Hidden spans", m.hidden_spans); add("Covered spans", m.covered_spans); break;
    case "S3": add("Source", sourceLabel(m.source)); add("Model", m.model); add("Fields found", m.fields_found != null ? `${m.fields_found}/${m.fields_total}` : null); add("Line items", m.line_items); add("Hidden text not sent", m.input?.hidden_chars_not_sent || null); break;
    case "S4": add("Text from", m.text_source); add("Critical values", m.critical_grounded); add("Lines", m.lines_grounded); if (m.ocr?.used) add("OCR boxes", m.ocr.boxes); (m.normalisations ?? []).slice(0, 3).forEach((n: string) => add("Note", n)); break;
    case "S5": Object.entries(m.checks ?? {}).forEach(([k, v]) => add(k, v)); break;
    case "S6": add("Matched by", (m.matched_by ?? []).join(" + ") || "nothing"); add("Name on invoice", m.name_on_invoice); add("Tax ID on invoice", m.tax_id_on_invoice); break;
    case "S7": add("PO", m.po_number); add("Inferred", m.inferred ? "yes" : null); add("PO value", m.po_value != null ? money(m.po_value) : null); if (m.subtotal_vs_po) add("Subtotal vs PO prices", `${money(m.subtotal_vs_po.invoice)} vs ${money(m.subtotal_vs_po.at_po_prices)}`); break;
    case "S8": add("Compared with", m.compared_with); add("Normalised number", m.normalised_number); add("Delivery ref", m.delivery_evidence?.reference); break;
    case "S9": add("Effective tax", m.effective_tax_rate != null ? pct(m.effective_tax_rate, 1) : null); add("Expected tax", m.expected_tax_rate != null ? pct(m.expected_tax_rate, 1) : null); add("Over-billing policy", m.overbilling_policy); break;
    case "S10": add("Decision", m.decision); add("Approved", money(m.approved_amount)); add("Held", money(m.held_amount)); break;
    case "S11": add("Ledger", m.ledger); (m.payment_blocks_applied ?? []).forEach((b: any) => add("Payment block", typeof b === "string" ? b : b.invoice_no ?? JSON.stringify(b))); break;
  }
  return out;
}
