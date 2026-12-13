import { useState } from "react";
import { api, fmtDate } from "../api";
import { Alert, Modal } from "../components/Bits";
import { useAsync, useTitle } from "../guards";

const EMPTY = { name: "", email: "", phone: "", role: "counselor", password: "" };

export default function Users() {
  useTitle("Users");
  const { data, error, loading, reload } = useAsync(() => api("/api/users"));
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const users = data || [];

  async function addUser(event) {
    event.preventDefault();
    setErr("");
    setBusy(true);
    try {
      await api("/api/users", {
        method: "POST",
        body: { ...form, email: form.email || null, phone: form.phone || null },
      });
      setShowAdd(false);
      setForm(EMPTY);
      setMsg(`Created ${form.name}.`);
      reload();
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function patch(user, body) {
    setErr("");
    try {
      await api(`/api/users/${user.id}`, { method: "PATCH", body });
      reload();
    } catch (e) {
      setErr(e.message);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Users</h1>
          <p className="text-sm text-slate-500">Create accounts and set roles</p>
        </div>
        <button className="btn-primary" onClick={() => setShowAdd(true)}>
          + Add user
        </button>
      </div>

      <Alert message={msg} tone="success" />
      <Alert message={err || error} />

      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-slate-100">
              <th className="th">Name</th>
              <th className="th">Contact</th>
              <th className="th">Role</th>
              <th className="th">Status</th>
              <th className="th">Created</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td className="td text-slate-400" colSpan={5}>
                  Loading…
                </td>
              </tr>
            ) : (
              users.map((user) => (
                <tr key={user.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50">
                  <td className="td font-medium text-slate-800">{user.name}</td>
                  <td className="td text-xs text-slate-500">
                    {user.email || "—"}
                    <div className="font-mono">{user.phone || ""}</div>
                  </td>
                  <td className="td">
                    <select
                      className="input w-32 py-1.5 text-xs capitalize"
                      value={user.role}
                      onChange={(e) => patch(user, { role: e.target.value })}
                    >
                      <option value="admin">admin</option>
                      <option value="manager">manager</option>
                      <option value="counselor">counselor</option>
                    </select>
                  </td>
                  <td className="td">
                    <button
                      onClick={() => patch(user, { active: !user.active })}
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${
                        user.active
                          ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                          : "bg-slate-100 text-slate-500 ring-slate-200"
                      }`}
                    >
                      {user.active ? "Active" : "Disabled"}
                    </button>
                  </td>
                  <td className="td text-xs text-slate-400">{fmtDate(user.created_at)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {showAdd ? (
        <Modal
          title="Add user"
          onClose={() => setShowAdd(false)}
          footer={
            <>
              <button className="btn-secondary" onClick={() => setShowAdd(false)}>
                Cancel
              </button>
              <button className="btn-primary" form="add-user" disabled={busy}>
                {busy ? "Creating…" : "Create user"}
              </button>
            </>
          }
        >
          <form id="add-user" onSubmit={addUser} className="space-y-3">
            <div>
              <label className="label">Name *</label>
              <input
                className="input"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Email</label>
              <input
                className="input"
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Phone</label>
              <input
                className="input"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
              />
            </div>
            <div>
              <label className="label">Role</label>
              <select
                className="input"
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
              >
                <option value="counselor">Counselor</option>
                <option value="manager">Manager</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div>
              <label className="label">Password *</label>
              <input
                className="input"
                type="text"
                required
                minLength={6}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                placeholder="At least 6 characters"
              />
            </div>
            <Alert message={err} />
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
