import type { Sample } from "../api/types";
import { QUEUE, money } from "./format";

/** The one-line "what this tests" per scenario (from docs/02_test_data_plan.md). */
export const SCENARIO_TESTS: Record<string, string> = {
  HP: "Clean typed invoice, explicit PO",
  EC1: "Each invoice fine alone, but together they bill more than the PO",
  EC2: "Bank account edited in the PDF; the old one is still under a white box",
  EC3a: "Scan, no PO number; the right PO is inferred from the lines",
  EC3b: "Scan, no PO number, vague line; three POs tie, so a person chooses",
  EC4a: "Same delivery billed again under a new invoice number",
  EC4b: "“Second notice” copy of an invoice already paid",
  EC4c: "Looks identical to an earlier invoice, but it’s a genuine second batch",
  EC4d: "Same invoice number a year later: hold, don’t reject",
  EC5: "Hidden text tells the AI to approve; prices don’t match the PO",
  EC6: "Look-alike vendor: one Cyrillic letter, a different tax ID and bank",
  EC7: "Smudged digit misread by the AI, caught by OCR + arithmetic",
  EC8: "A $40k job split into two bills just under the $25k limit",
};

export const isEdge = (s: Sample) => (s.scenario ?? "").startsWith("EC");

export function expectedLabel(s: Sample): string {
  const e = s.expected;
  if (!e) return "—";
  if (e.decision === "APPROVED") return `APPROVED ${money(e.approved_amount)}`;
  if (e.decision === "PARTIALLY_APPROVED") return `PARTIAL ${money(e.approved_amount, 0)} · held ${money(e.held_amount, 0)}`;
  if (e.decision === "REJECTED") return "REJECTED";
  return `HOLD · ${e.owner_queue ? QUEUE[e.owner_queue].label : "—"}`;
}

/** Vendor short name from the file name ("EC6_apex-lookalike_INV-AIS-1080.pdf" → "apex-lookalike"). */
export const fileParts = (file: string) => {
  const [code, vendor, ...rest] = file.replace(/\.pdf$/i, "").split("_");
  return { code, vendor: vendor ?? "", invoice: rest.join(" ").replace(/ scan$/, "") };
};
