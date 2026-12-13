import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Alert, Modal } from "../components/Bits";
import { useAsync, useTitle } from "../guards";

const EMPTY = { name: "", phone: "", student_name: "", notes: "", counselor_id: "" };

export default function Parents() {
  useTitle("Parents");
  const { user } = useAuth();
  const isManager = user?.role === "admin" || user?.role === "manager";
  const { data, error, loading, reload } = useAsync(async () => {
    const [parents, counselors] = await Promise.all([
      api("/api/parents"),
      isManager ? api("/api/users?role=counselor") : Promise.resolve([]),
    ]);
    return { parents, counselors };
  }, [isManager]);

  const [search, setSearch] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const parents = data?.parents || [];
  const counselors = data?.counselors || [];
  const filtered = parents.filter((p) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return [p.name, p.phone, p.student_name, p.counselor_name]
      .filter(Boolean)
      .some((v) => v.toLowerCase().includes(q));
  });

  async function addParent(event) {
    event.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api("/api/parents", {
        method: "POST",
        body: { ...form, counselor_id: form.counselor_id || null },
      });
      setShowAdd(false);
      setForm(EMPTY);
      setMsg(`Added ${form.name}.`);
      reload();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function callParent(parent) {
    setMsg("");
    setErr("");
    try {
      await api("/api/calls", { method: "POST", body: { parent_id: parent.id, source: "web" } });
      setMsg(
        `Call request for ${parent.name} (${parent.phone}) sent to the counselor's phone. ` +
          "If the APK is not connected, open Call history and use “Simulate recording upload” to test the pipeline."
      );
    } catch (e) {
      setErr(e.message);
    }
  }

  async function importCsv(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setErr("");
    setMsg("");
    const body = new FormData();
    body.append("file", file);
    try {
      const res = await api("/api/parents/import", { method: "POST", form: body });
      setMsg(`Imported ${res.created} parents, skipped ${res.skipped}.`);
      reload();
    } catch (e) {
      setErr(e.message);
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Parents</h1>
          <p className="text-sm text-slate-500">Add, search and call parents</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={importCsv}
          />
          <button className="btn-secondary" onClick={() => fileRef.current?.click()}>
            Import CSV
          </button>
          <button className="btn-primary" onClick={() => setShowAdd(true)}>
            + Add parent
          </button>
        </div>
      </div>

      <Alert message={msg} tone="success" />
      <Alert message={err || error} />

      <div className="card">
        <div className="border-b border-slate-100 p-3">
          <input
            className="input"
            placeholder="Search by parent, student, phone or counselor…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-slate-100">
                <th className="th">Parent</th>
                <th className="th">Student</th>
                <th className="th">Phone</th>
                {isManager ? <th className="th">Counselor</th> : null}
                <th className="th text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td className="td text-slate-400" colSpan={5}>
                    Loading…
                  </td>
                </tr>
              ) : error ? (
                <tr>
                  <td className="td text-slate-400" colSpan={5}>
                    Error loading parents: {error}
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td className="td text-slate-400" colSpan={5}>
                    No parents found.
                  </td>
                </tr>
              ) : (
                filtered.map((parent) => (
                  <tr key={parent.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50">
                    <td className="td font-medium text-slate-800">{parent.name}</td>
                    <td className="td">{parent.student_name || "—"}</td>
                    <td className="td font-mono text-xs">{parent.phone}</td>
                    {isManager ? (
                      <td className="td text-slate-500">{parent.counselor_name || "Unassigned"}</td>
                    ) : null}
                    <td className="td">
                      <div className="flex justify-end gap-2">
                        <Link
                          to={`/calls?parent_id=${parent.id}`}
                          className="btn-secondary px-2.5 py-1.5 text-xs"
                        >
                          Calls
                        </Link>
                        <button
                          className="btn-primary px-2.5 py-1.5 text-xs"
                          onClick={() => callParent(parent)}
                        >
                          ☎ Call
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400">
          {filtered.length} of {parents.length} parents
        </div>
      </div>

      {showAdd ? (
        <Modal
          title="Add parent"
          onClose={() => setShowAdd(false)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setShowAdd(false)}>
                Cancel
              </button>
              <button className="btn-primary" form="add-parent" disabled={busy}>
                {busy ? "Saving…" : "Save parent"}
              </button>
            </>
          }
        >
          <form id="add-parent" onSubmit={addParent} className="space-y-3">
            <div>
              <label className="label">Parent name *</label>
              <input
                className="input"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Phone *</label>
              <input
                className="input"
                required
                placeholder="10-digit mobile number"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Student name</label>
              <input
                className="input"
                value={form.student_name}
                onChange={(e) => setForm({ ...form, student_name: e.target.value })}
              />
            </div>
            {isManager ? (
              <div>
                <label className="label">Assign to counselor</label>
                <select
                  className="input"
                  value={form.counselor_id}
                  onChange={(e) => setForm({ ...form, counselor_id: e.target.value })}
                >
                  <option value="">Unassigned</option>
                  {counselors.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}
            <div>
              <label className="label">Notes</label>
              <textarea
                className="input"
                rows={2}
                value={form.notes}
                onChange={(e) => setForm({ ...form, notes: e.target.value })}
              />
            </div>
            <Alert message={err} />
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
