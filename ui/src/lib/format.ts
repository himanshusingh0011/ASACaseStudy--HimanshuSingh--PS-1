import type { CSSProperties } from "react";
import type { Decision, QueueName, Severity, StageStatus } from "../api/types";

export const money = (v: number | null | undefined, digits = 2) =>
  v == null || Number.isNaN(v) ? "—"
    : (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const moneyShort = (v: number | null | undefined) => money(v, Math.abs(v ?? 0) >= 1000 && Number.isInteger(v ?? 0.5) ? 0 : 2);

export const qty = (v: number | null | undefined) =>
  v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 2 });

export const pct = (v: number | null | undefined, digits = 0) =>
  v == null ? "—" : `${(v * 100).toFixed(digits)}%`;

export const time = (iso?: string | null) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
};

export const dateTime = (iso?: string | null) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return `${d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })} · ${time(iso)}`;
};

export const ago = (iso?: string | null) => {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
};

export const titleCase = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

// ------------------------------------------------------------------ colours (from the design export)

export const SEV_STYLE: Record<Severity, { color: string; background: string }> = {
  REJECT: { color: "#B23A0A", background: "#FDECE4" },
  HOLD: { color: "#4338CA", background: "#EEF0FE" },
  PARTIAL: { color: "#8F5A12", background: "#FDF3E1" },
  WARN: { color: "#6F5500", background: "#FAF1CC" },
  INFO: { color: "#525252", background: "#F1F1EF" },
};
export const SEV_ORDER: Severity[] = ["REJECT", "HOLD", "PARTIAL", "WARN", "INFO"];

export const DECISION: Record<Decision, {
  label: string; short: string; color: string; deep: string; bg: string; border: string; gradient: string;
}> = {
  APPROVED: {
    label: "Approved", short: "APPROVED", color: "#177A4F", deep: "#145F3E", bg: "#E8F5EE", border: "#D3E9DC",
    gradient: "radial-gradient(120% 90% at 0% 0%,#DCEBF5 0%,rgba(220,235,245,0) 45%),radial-gradient(90% 120% at 100% 0%,#BFE3CF 0%,rgba(191,227,207,0) 55%),linear-gradient(115deg,#F1F8F3 0%,#E2F2E8 55%,#D3EBDD 100%)",
  },
  PARTIALLY_APPROVED: {
    label: "Partially approved", short: "PARTIAL", color: "#8F5A12", deep: "#6E4508", bg: "#FDF3E1", border: "#F1E2CF",
    gradient: "radial-gradient(120% 90% at 0% 0%,#DCE8F5 0%,rgba(220,232,245,0) 45%),radial-gradient(90% 120% at 100% 0%,#F4B9A6 0%,rgba(244,185,166,0) 55%),linear-gradient(115deg,#FBF1E3 0%,#F8E1CB 55%,#F6D3B8 100%)",
  },
  ON_HOLD: {
    label: "On hold", short: "ON HOLD", color: "#4338CA", deep: "#2E2A8A", bg: "#EEF0FE", border: "#DEDCF4",
    gradient: "radial-gradient(120% 90% at 0% 0%,#D9D3F0 0%,rgba(217,211,240,0) 50%),radial-gradient(90% 120% at 100% 0%,#F3C4CF 0%,rgba(243,196,207,0) 55%),linear-gradient(115deg,#F4F2FB 0%,#ECE8F8 55%,#F3E2EA 100%)",
  },
  REJECTED: {
    label: "Rejected", short: "REJECTED", color: "#B23A0A", deep: "#8A2D08", bg: "#FDECE4", border: "#F3D6C8",
    gradient: "radial-gradient(120% 90% at 0% 0%,#F6E3DA 0%,rgba(246,227,218,0) 45%),radial-gradient(90% 120% at 100% 0%,#F2A38F 0%,rgba(242,163,143,0) 55%),linear-gradient(115deg,#FCF1EC 0%,#F9E1D6 55%,#F6D0C1 100%)",
  },
};

export const decisionPill = (d: Decision | null | undefined) =>
  d ? { color: DECISION[d].color, background: DECISION[d].bg } : { color: "#525252", background: "#F1F1EF" };

export const QUEUE: Record<QueueName, { label: string; color: string; deep: string; bg: string }> = {
  FRAUD_REVIEW: { label: "Fraud Review", color: "#9F1239", deep: "#8E1838", bg: "#FBE3E9" },
  MANAGER_APPROVAL: { label: "Manager Approval", color: "#3730A3", deep: "#3730A3", bg: "#EEF0FE" },
  PROCUREMENT: { label: "Procurement", color: "#0F766E", deep: "#0F5F58", bg: "#DDF1EE" },
  VENDOR_FOLLOWUP: { label: "Vendor Follow-up", color: "#8A5A1F", deep: "#7A4E18", bg: "#F6EEDF" },
  AP_REVIEW: { label: "AP Review", color: "#334155", deep: "#334155", bg: "#EAEEF3" },
};
export const QUEUE_ORDER: QueueName[] = ["FRAUD_REVIEW", "MANAGER_APPROVAL", "PROCUREMENT", "VENDOR_FOLLOWUP", "AP_REVIEW"];

export const DOT: Record<StageStatus, CSSProperties> = {
  passed: { background: "#1F8A5B" },
  warning: { background: "#B7791F" },
  failed: { background: "#4F46E5" },
  error: { background: "#C2410C" },
  skipped: { background: "#FFFFFF", border: "1.5px dashed #BDBDBD" },
  pending: { background: "#FFFFFF", border: "1.5px solid #D4D4D4" },
  running: { background: "#FFFFFF", border: "2px solid #E5E5E5", borderTopColor: "#1F1F1F", animation: "spin .9s linear infinite" },
};

/** "replay:simulated" → "replay · simulated"; null → "no AI". */
export const sourceLabel = (s?: string | null) => (s ? s.replace(":", " · ") : "no AI answer");
