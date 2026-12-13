import { RESULT, STATUS } from "../api";

export function StatusBadge({ status }) {
  const meta = STATUS[status] || { label: status, cls: "bg-slate-100 text-slate-600 ring-slate-200" };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${meta.cls}`}
    >
      {meta.label}
    </span>
  );
}

export function ResultBadge({ status }) {
  const meta = RESULT[status] || { label: status, cls: "bg-slate-100 text-slate-600 ring-slate-200" };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${meta.cls}`}
    >
      {meta.label}
    </span>
  );
}

export function Score({ value, size = "md" }) {
  if (value === null || value === undefined) {
    return <span className="text-sm text-slate-400">—</span>;
  }
  const color =
    value >= 75 ? "text-emerald-600" : value >= 50 ? "text-amber-600" : "text-red-600";
  const sizes = { sm: "text-sm font-semibold", md: "text-lg font-bold", lg: "text-4xl font-extrabold" };
  return (
    <span className={color + " " + sizes[size]}>
      {value}
      <span className="text-xs font-medium text-slate-400">/100</span>
    </span>
  );
}

export function StatCard({ label, value, hint, accent = "text-slate-900" }) {
  return (
    <div className="card p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-2 text-3xl font-bold ${accent}`}>{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-400">{hint}</p> : null}
    </div>
  );
}

export function Modal({ title, children, onClose, footer }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/40 p-0 sm:items-center sm:p-4">
      <div className="w-full max-w-lg rounded-t-2xl bg-white shadow-xl sm:rounded-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          <button
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close"
          >
            ✕
          </button>
        </div>
        <div className="max-h-[70vh] overflow-y-auto px-5 py-4">{children}</div>
        {footer ? (
          <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3">{footer}</div>
        ) : null}
      </div>
    </div>
  );
}

export function Alert({ message, tone = "error" }) {
  if (!message) return null;
  const tones = {
    error: "border-red-200 bg-red-50 text-red-700",
    success: "border-emerald-200 bg-emerald-50 text-emerald-700",
    info: "border-sky-200 bg-sky-50 text-sky-700",
  };
  return (
    <div className={`rounded-lg border px-3 py-2 text-sm ${tones[tone] || tones.info}`}>{message}</div>
  );
}

export function Spinner({ label = "Loading…" }) {
  return <div className="py-12 text-center text-sm text-slate-400">{label}</div>;
}
