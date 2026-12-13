import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, fmtDate, fmtDur, STATUS } from "../api";
import { useAuth } from "../auth";
import { Alert, Score, StatusBadge } from "../components/Bits";
import { useAsync, useTitle } from "../guards";

const FILTERS = [
  { key: "", label: "All" },
  { key: "done", label: "Done" },
  { key: "uploaded", label: "Uploaded" },
  { key: "processing", label: "Processing" },
  { key: "requested", label: "Requested" },
  { key: "failed", label: "Failed" },
  { key: "recording_missing", label: "Missing" },
];

export default function Calls() {
  useTitle("Call history");
  const { user } = useAuth();
  const [params] = useSearchParams();
  const parentId = params.get("parent");
  const [statusFilter, setStatusFilter] = useState("");

  const { data, error, loading } = useAsync(async () => {
    const query = new URLSearchParams();
    if (statusFilter) query.set("status_filter", statusFilter);
    if (parentId) query.set("parent_id", parentId);
    const calls = await api(`/api/calls?${query.toString()}`);
    return { calls };
  }, [statusFilter, parentId]);

  const isManager = user?.role === "admin" || user?.role === "manager";
  const calls = data?.calls || [];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Call history</h1>
        <p className="text-sm text-slate-500">
          Date, duration and processing status{parentId ? " for this parent" : ""}
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {FILTERS.map((item) => (
          <button
            key={item.key}
            onClick={() => setStatusFilter(item.key)}
            className={`rounded-full px-3 py-1.5 text-xs font-medium ring-1 ring-inset transition ${
              statusFilter === item.key
                ? "bg-indigo-600 text-white ring-indigo-600"
                : "bg-white text-slate-600 ring-slate-200 hover:bg-slate-50"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      <Alert message={error} />

      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-slate-100">
              <th className="th">Parent</th>
              {isManager ? <th className="th">Counselor</th> : null}
              <th className="th">Date</th>
              <th className="th">Duration</th>
              <th className="th">Status</th>
              <th className="th">Score</th>
              <th className="th"></th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td className="td text-slate-400" colSpan={7}>
                  Loading…
                </td>
              </tr>
            ) : calls.length === 0 ? (
              <tr>
                <td className="td text-slate-400" colSpan={7}>
                  No calls in this filter.
                </td>
              </tr>
            ) : (
              calls.map((call) => (
                <tr key={call.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50">
                  <td className="td">
                    <Link to={`/calls/${call.id}`} className="font-medium text-slate-800 hover:text-indigo-600">
                      {call.parent_name || "Unknown"}
                    </Link>
                    <div className="text-xs text-slate-400">{call.student_name || "—"}</div>
                  </td>
                  {isManager ? <td className="td text-slate-500">{call.counselor_name}</td> : null}
                  <td className="td whitespace-nowrap text-xs text-slate-500">{fmtDate(call.started_at)}</td>
                  <td className="td">{fmtDur(call.duration_seconds)}</td>
                  <td className="td">
                    <StatusBadge status={call.status} />
                  </td>
                  <td className="td">
                    <Score value={call.report_score} size="sm" />
                  </td>
                  <td className="td text-right">
                    <Link to={`/calls/${call.id}`} className="text-xs font-medium text-indigo-600 hover:underline">
                      Open
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-slate-400">
        Statuses: {Object.values(STATUS).map((s) => s.label).join(" · ")}
      </p>
    </div>
  );
}
