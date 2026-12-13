import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Alert } from "../components/Bits";
import { useAsync, useTitle } from "../guards";

export default function Checklist() {
  useTitle("Checklist");
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const { data, error, loading, reload } = useAsync(() => api("/checklist"));
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [draft, setDraft] = useState({ text: "", weight: 2 });
  const [edits, setEdits] = useState({});

  const items = data || [];

  function updateLocal(id, patch) {
    setEdits((prev) => ({ ...prev, [id]: { ...(prev[id] || {}), ...patch } }));
  }

  async function save(item) {
    const patch = edits[item.id];
    if (!patch) return;
    setErr("");
    try {
      await api(`/checklist/${item.id}`, { method: "PATCH", body: patch });
      setEdits((prev) => {
        const next = { ...prev };
        delete next[item.id];
        return next;
      });
      setMsg("Checklist item updated.");
      reload();
    } catch (e) {
      setErr(e.message);
    }
  }

  async function toggleActive(item) {
    try {
      await api(`/checklist/${item.id}`, {
        method: "PATCH",
        body: { active: !item.active },
      });
      reload();
    } catch (e) {
      setErr(e.message);
    }
  }

  async function addItem(event) {
    event.preventDefault();
    if (!draft.text.trim()) return;
    setErr("");
    try {
      await api("/checklist", {
        method: "POST",
        body: { text: draft.text.trim(), weight: Number(draft.weight) || 1, order_index: items.length },
      });
      setDraft({ text: "", weight: 2 });
      setMsg("Checklist item added.");
      reload();
    } catch (e) {
      setErr(e.message);
    }
  }

  async function remove(item) {
    if (!window.confirm(`Remove "${item.text}"?`)) return;
    try {
      await api(`/checklist/${item.id}`, { method: "DELETE" });
      setMsg("Checklist item removed.");
      reload();
    } catch (e) {
      setErr(e.message);
    }
  }

  const totalWeight = items.filter((i) => i.active).reduce((sum, i) => sum + (i.weight || 1), 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Checklist</h1>
          <p className="text-sm text-slate-500">
            What the AI checks in every call · {totalWeight} active points
          </p>
        </div>
        {!isAdmin ? <p className="text-xs text-slate-400">Only an admin can edit this list.</p> : null}
      </div>

      <Alert message={msg} tone="success" />
      <Alert message={err || error} />

      {isAdmin ? (
        <form onSubmit={addItem} className="card flex flex-col gap-2 p-4 sm:flex-row">
          <input
            className="input flex-1"
            placeholder="New checklist item, e.g. Asked about the student's attendance"
            value={draft.text}
            onChange={(e) => setDraft({ ...draft, text: e.target.value })}
          />
          <input
            type="number"
            min="1"
            max="5"
            className="input sm:w-24"
            value={draft.weight}
            onChange={(e) => setDraft({ ...draft, weight: e.target.value })}
            title="Weight"
          />
          <button className="btn-primary" disabled={!draft.text.trim()}>
            Add item
          </button>
        </form>
      ) : null}

      <div className="card overflow-hidden">
        {loading ? (
          <p className="p-6 text-sm text-slate-400">Loading…</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((item, index) => {
              const edit = edits[item.id] || {};
              return (
                <li key={item.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
                  <span className="w-6 shrink-0 text-xs font-semibold text-slate-400">{index + 1}.</span>
                  {isAdmin ? (
                    <>
                      <input
                        className="input flex-1"
                        value={edit.text ?? item.text}
                        onChange={(e) => updateLocal(item.id, { text: e.target.value })}
                      />
                      <div className="flex items-center gap-2">
                        <div>
                          <input
                            type="number"
                            min="1"
                            max="5"
                            className="input w-20"
                            value={edit.weight ?? item.weight}
                            onChange={(e) => updateLocal(item.id, { weight: Number(e.target.value) })}
                            title="Weight"
                          />
                        </div>
                        <label className="flex items-center gap-1.5 text-xs text-slate-500">
                          <input
                            type="checkbox"
                            checked={item.active}
                            onChange={() => toggleActive(item)}
                            className="h-4 w-4 rounded border-slate-300"
                          />
                          Active
                        </label>
                        <button
                          className="btn-secondary px-2.5 py-1.5 text-xs"
                          onClick={() => save(item)}
                          disabled={!edits[item.id]}
                        >
                          Save
                        </button>
                        <button className="btn-danger px-2.5 py-1.5 text-xs" onClick={() => remove(item)}>
                          Delete
                        </button>
                      </div>
                    </>
                  ) : (
                    <div className="flex flex-1 items-center justify-between gap-3">
                      <span className={item.active ? "text-sm text-slate-700" : "text-sm text-slate-400 line-through"}>
                        {item.text}
                      </span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">
                        weight {item.weight}
                      </span>
                    </div>
                  )}
                </li>
              );
            })}
            {items.length === 0 ? <li className="p-6 text-sm text-slate-400">No checklist items yet.</li> : null}
          </ul>
        )}
      </div>
    </div>
  );
}
