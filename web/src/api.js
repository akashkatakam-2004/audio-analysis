const BASE = import.meta.env.VITE_API_URL || "/api";

let token = localStorage.getItem("token");

export function setToken(value) {
  token = value;
  if (value) localStorage.setItem("token", value);
  else localStorage.removeItem("token");
}

export function getToken() {
  return token;
}

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const res = await fetch(`${BASE}${path}`, { method, headers, body: payload });

  if (res.status === 401) {
    setToken(null);
    if (!window.location.pathname.startsWith("/login")) window.location.href = "/login";
    throw new Error("Session expired. Please sign in again.");
  }

  if (!res.ok) {
    let detail;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* ignore */
    }
    throw new Error(typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : res.statusText);
  }

  if (res.status === 204) return null;
  const type = res.headers.get("content-type") || "";
  return type.includes("application/json") ? res.json() : res;
}

export const fmtDate = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })
    : "—";

export const fmtDur = (seconds) => {
  if (!seconds) return "—";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return m ? `${m}m ${s}s` : `${s}s`;
};

export const fmtClock = (seconds) => {
  if (seconds === null || seconds === undefined) return "";
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
};

export const STATUS = {
  requested: { label: "Call requested", cls: "bg-amber-50 text-amber-700 ring-amber-200" },
  dialing: { label: "Dialing", cls: "bg-sky-50 text-sky-700 ring-sky-200" },
  uploaded: { label: "Uploaded", cls: "bg-blue-50 text-blue-700 ring-blue-200" },
  processing: { label: "Processing", cls: "bg-indigo-50 text-indigo-700 ring-indigo-200" },
  done: { label: "Done", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  failed: { label: "Failed", cls: "bg-red-50 text-red-700 ring-red-200" },
  recording_missing: { label: "Recording missing", cls: "bg-orange-50 text-orange-700 ring-orange-200" },
};

export const RESULT = {
  done: { label: "Done", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  missed: { label: "Missed", cls: "bg-red-50 text-red-700 ring-red-200" },
  unclear: { label: "Unclear", cls: "bg-amber-50 text-amber-700 ring-amber-200" },
};
