import { Link } from "react-router-dom";
import { useState } from "react";
import { api, fmtDate, fmtDur } from "../api";
import { useAuth } from "../auth";
import { Alert, Score, StatCard, StatusBadge } from "../components/Bits";
import { useAsync, useTitle } from "../guards";

export default function Dashboard() {
  useTitle("Dashboard");
  const { user, canReview } = useAuth();
  const { data, error, loading, reload } = useAsync(async () => {
    const [dash, config] = await Promise.all([api("/api/dashboard"), api("/api/admin/config")]);
    return { ...dash, config };
  });
  const [msg, setMsg] = useState("");
  const [running, setRunning] = useState(false);

  async function runBatch() {
    setRunning(true);
    setMsg("");
    try {
      const res = await api("/api/admin/pipeline/run?limit=20", { method: "POST" });
      setMsg(`Batch finished. Processed ${res.processed} call(s).`);
      reload();
    } catch (err) {
      setMsg(err.message);
    } finally {
      setRunning(false);
    }
  }

  if (loading) return <p className="py-12 text-center text-sm text-slate-400">Loading dashboard…</p>;
  if (error) return <Alert message={error} />;
  if (!data) return <p className="py-12 text-center text-sm text-slate-400">No data available.</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Hello, {user?.name?.split(" ")[0]}
          </h1>
          <p className="text-sm text-slate-500">
            {user?.role === "counselor"
              ? "Your calls, reports and score"
              : "Team calls, reports and counselor scores"}
          </p>
        </div>
        {canReview ? (
          <button className="btn-secondary" onClick={runBatch} disabled={running}>
            {running ? "Running…" : "Run AI batch now"}
          </button>
        ) : null}
      </div>

      <Alert message={msg} tone="success" />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Calls today" value={data.calls_today} />
        <StatCard label="Pending reports" value={data.pending_reports} hint="requested · uploaded · processing" />
        <StatCard
          label="Average score"
          value={data.avg_score ?? "—"}
          hint="last 30 days"
          accent={
            data.avg_score >= 75
              ? "text-emerald-600"
              : data.avg_score >= 50
                ? "text-amber-600"
                : data.avg_score != null
                  ? "text-red-600"
                  : "text-slate-900"
          }
        />
        <StatCard label="Parents" value={data.total_parents} />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card lg:col-span-2">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Recent calls</h2>
            <Link to="/calls" className="text-xs font-medium text-indigo-600 hover:underline">
              View all
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-slate-100">
                  <th className="th">Parent</th>
                  <th className="th">When</th>
                  <th className="th">Status</th>
                  <th className="th">Score</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_calls.length === 0 ? (
                  <tr>
                    <td className="td text-slate-400" colSpan={4}>
                      No calls yet.
                    </td>
                  </tr>
                ) : (
                  data.recent_calls.map((call) => (
                    <tr key={call.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50">
                      <td className="td">
                        <Link to={`/calls/${call.id}`} className="font-medium text-slate-800 hover:text-indigo-600">
                          {call.parent_name || "Unknown"}
                        </Link>
                        <div className="text-xs text-slate-400">{call.student_name || "—"}</div>
                      </td>
                      <td className="td whitespace-nowrap text-xs text-slate-500">{fmtDate(call.started_at)}</td>
                      <td className="td">
                        <StatusBadge status={call.status} />
                      </td>
                      <td className="td">
                        <Score value={call.report_score} size="sm" />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Call pipeline</h2>
          <p className="mt-1 text-xs text-slate-400">
            Uploaded calls are processed automatically every 3 hours. Score is computed by code from
            the checklist JSON.
          </p>
          <div className="mt-4 space-y-2">
            {Object.entries(data.calls_by_status).length === 0 ? (
              <p className="text-sm text-slate-400">No calls yet.</p>
            ) : (
              Object.entries(data.calls_by_status).map(([status, count]) => (
                <div key={status} className="flex items-center justify-between text-sm">
                  <StatusBadge status={status} />
                  <span className="font-semibold text-slate-700">{count}</span>
                </div>
              ))
            )}
          </div>
          <div className="mt-5 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
            <p className="font-semibold text-slate-600">AI provider</p>
            <p className="mt-1">
              <span className="font-mono text-slate-700">{data.config?.ai_provider}</span>
              {data.config?.ai_model ? (
                <span className="ml-1 text-slate-400">· {data.config.ai_model}</span>
              ) : null}
            </p>
            <p className="mt-2">
              Change <span className="font-mono">AI_PROVIDER</span> in the backend .env after the
              model test passes.
            </p>
          </div>
          <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
            <p className="font-semibold text-slate-600">Demo tip</p>
            <p className="mt-1">
              Add a call from the Parents screen, then press "Run AI batch now" to see a report in
              seconds instead of waiting for the job.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
