import { cn } from "@/lib/utils";

const STATUS_STYLE_MAP: Record<string, string> = {
  REQUEST_SENT: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ALREADY_CONNECTED: "bg-blue-50 text-blue-700 border-blue-200",
  MATCHED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  ELIGIBLE: "bg-emerald-50 text-emerald-700 border-emerald-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  VALID: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PASSED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  COMPLETED: "bg-emerald-50 text-emerald-700 border-emerald-200",

  COLLEGE_MISMATCH: "bg-rose-50 text-rose-700 border-rose-200",
  MUTUAL_CONNECTION_FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  REQUEST_FAILED: "bg-rose-50 text-rose-700 border-rose-200",
  INVALID: "bg-rose-50 text-rose-700 border-rose-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  FAILED: "bg-rose-50 text-rose-700 border-rose-200",

  COLLEGE_UNVERIFIED: "bg-amber-50 text-amber-800 border-amber-200",
  MUTUAL_CONNECTION_UNVERIFIED: "bg-amber-50 text-amber-800 border-amber-200",
  STATUS_UNVERIFIED: "bg-amber-50 text-amber-800 border-amber-200",
  MANUAL_REVIEW_REQUIRED: "bg-amber-50 text-amber-800 border-amber-200",
  DUPLICATE_FLAGGED: "bg-amber-50 text-amber-800 border-amber-200",
  INCOMPLETE: "bg-amber-50 text-amber-800 border-amber-200",
  REVIEW_REQUIRED: "bg-amber-50 text-amber-800 border-amber-200",

  REQUEST_PENDING: "bg-indigo-50 text-indigo-700 border-indigo-200",
  USER_NOT_FOUND: "bg-slate-100 text-slate-600 border-slate-200",
  SKIPPED: "bg-slate-100 text-slate-600 border-slate-200",
  NOT_EVALUATED: "bg-slate-100 text-slate-600 border-slate-200",
  PENDING_REVIEW: "bg-slate-100 text-slate-600 border-slate-200",
};

export function StatusBadge({ status, className }: { status: string; className?: string }) {
  const style = STATUS_STYLE_MAP[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-tight whitespace-nowrap",
        style,
        className
      )}
    >
      {status.replaceAll("_", " ")}
    </span>
  );
}
