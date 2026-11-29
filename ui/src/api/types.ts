// Shapes returned by the FastAPI backend (app/api/main.py). Kept loose where the backend is open-ended.

export type Severity = "REJECT" | "HOLD" | "PARTIAL" | "WARN" | "INFO";
export type Decision = "APPROVED" | "PARTIALLY_APPROVED" | "ON_HOLD" | "REJECTED";
export type QueueName = "FRAUD_REVIEW" | "MANAGER_APPROVAL" | "PROCUREMENT" | "VENDOR_FOLLOWUP" | "AP_REVIEW";
export type StageStatus = "pending" | "running" | "passed" | "warning" | "failed" | "skipped" | "error";
export type Mode = "auto" | "live" | "replay";

export interface Finding {
  rule: string;
  severity: Severity;
  stage: string;
  message: string;
  evidence: Record<string, any>;
  queue: QueueName | null;
}

export interface Stage {
  key: string;
  name: string;
  status: StageStatus;
  started_at?: string;
  duration_ms: number;
  findings: Finding[];
  summary: Record<string, any>;
}

export interface Where {
  page: number;
  bbox: [number, number, number, number];
  source: string;
  match: string;
}

export interface FieldValue {
  name: string;
  value: any;
  model_value: any;
  source_text: string | null;
  page_text: string | null;
  grounded: boolean;
  where: Where | null;
  confidence: number | null;
  critical: boolean;
  confirmed_by: string[];
  readings: Record<string, any>;
  notes: string[];
  extra: Record<string, any>;
}

export interface InvoiceLine {
  index: number;
  sku: string | null;
  description: string | null;
  qty: number | null;
  unit_price: number | null;
  amount: number | null;
  confidence?: number | null;
  grounded: boolean;
  where: Where | null;
  po_line: { po_number: string; line_no: number; sku: string; description: string; qty: number; unit_price: number } | null;
  match: { by: string; score: number } | null;
  notes: string[];
}

export interface DecisionRecord {
  decision: Decision;
  headline: string;
  invoice_total: number | null;
  approved_amount: number;
  held_amount: number;
  owner_queue: QueueName | null;
  other_queues: QueueName[];
  reasons: Finding[];
  next_action: string;
  side_effects: Array<Record<string, any>>;
  counts: Record<Severity, number>;
  rules_fired: string[];
  vendor_id: string | null;
  vendor_confirmed: boolean;
  po_number: string | null;
  po_inferred: boolean;
}

export interface RunResult {
  run_id: string;
  filename: string;
  sha256: string | null;
  rules_version: string;
  started_at: string;
  finished_at: string;
  decision: DecisionRecord;
  stages: Stage[];
  findings?: Finding[];
  invoice: { fields: Record<string, FieldValue>; lines: InvoiceLine[] } | null;
  extraction_meta: { source: string | null; model: string | null; attempts: any[] } | null;
  status?: "finished" | "running" | "failed";
}

export type RunEvent =
  | { type: "run_started"; run_id: string; filename: string; at: string; stages: { key: string; name: string }[] }
  | { type: "stage_started"; run_id: string; key: string; name: string }
  | { type: "stage_finished"; run_id: string; stage: Stage }
  | { type: "run_finished"; run_id: string; result: RunResult }
  | { type: "run_failed"; run_id: string; error: string };

export interface RunRow {
  run_id: string;
  filename: string;
  started_at: string;
  finished_at?: string;
  decision: Decision | null;
  invoice_no: string | null;
  vendor_id: string | null;
  vendor_name?: string | null;
  vendor_confirmed?: boolean;
  scenario?: string | null;
  source?: string | null;
  total: number | null;
  approved: number | null;
  held: number | null;
  owner_queue: QueueName | null;
  rules_version?: string;
  status: "running" | "finished";
}

export interface Sample {
  file: string;
  scenario: string | null;
  title: string | null;
  scanned: boolean;
  size_kb: number;
  expected: {
    decision: Decision;
    approved_amount: number | null;
    held_amount: number | null;
    owner_queue: QueueName | null;
    rules_must_fire: string[];
  } | null;
}

export interface Dashboard {
  runs: number;
  by_decision: Partial<Record<Decision, number>>;
  straight_through_rate: number | null;
  value: { invoiced: number; approved: number; held: number; rejected: number };
  by_queue: { queue: QueueName; count: number }[];
  top_rules: { rule: string; count: number; title: string | null }[];
  extraction_sources: Record<string, number>;
  median_run_ms: number | null;
  payment_blocks: { invoice_no: string; vendor_id: string; reason: string | null }[];
  recent: RunRow[];
}

export interface QueueItem {
  run_id: string;
  invoice_no: string | null;
  vendor_id: string | null;
  vendor_name: string | null;
  vendor_confirmed: boolean;
  scenario: string | null;
  filename: string;
  decision: Decision;
  total: number | null;
  held: number | null;
  headline: string | null;
  next_action: string | null;
  at: string;
}

export interface Vendor {
  vendor_id: string;
  legal_name: string;
  tax_id: string;
  status: string;
  payment_terms_days: number;
  bank_account_last4: string;
  phone: string;
}

export interface PurchaseOrder {
  po_number: string;
  vendor_id: string;
  po_date: string;
  currency: string;
  tax_rate: number;
  status: string;
  po_value: number;
  lines: { line_no: number; sku: string; description: string; qty: number; unit_price: number; approved_qty: number; open_qty: number }[];
}

export interface Reference { vendors: Vendor[]; purchase_orders: PurchaseOrder[]; ledger_size: number }

export interface RuleInfo { stage: string; title: string; fails?: Severity; then?: string }

export interface AppConfig {
  rules_version: string;
  extraction_mode: string;
  providers: { gemini: boolean; groq: boolean };
  company: string | null;
  policies: { overbilling: string; po_inference: string; auto_approve_ceiling: number; price_tolerance: number; max_upload_mb: number; max_pages: number };
  stages: Record<string, string>;
}

export interface PageSize { page: number; width: number; height: number }
