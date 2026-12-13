import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Alert } from "../components/Bits";

const DEMO = [
  { label: "Admin", id: "admin@brightpath.in", pw: "admin123" },
  { label: "Manager", id: "manager@brightpath.in", pw: "manager123" },
  { label: "Counselor", id: "ravi@brightpath.in", pw: "counselor123" },
];

export default function Login() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function onSubmit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(identifier.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600 text-xl text-white">
            ☎
          </div>
          <h1 className="text-xl font-bold text-slate-900">Counselor Call Analysis</h1>
          <p className="mt-1 text-sm text-slate-500">Sign in to review calls and reports</p>
        </div>

        <form onSubmit={onSubmit} className="card space-y-4 p-5">
          <div>
            <label className="label">Email or phone</label>
            <input
              className="input"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              placeholder="ravi@brightpath.in or 9876543210"
              autoComplete="username"
              required
            />
          </div>
          <div>
            <label className="label">Password</label>
            <input
              className="input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>
          <Alert message={error} />
          <button className="btn-primary w-full" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <div className="mt-4 card p-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Demo accounts</p>
          <div className="space-y-1.5">
            {DEMO.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => {
                  setIdentifier(item.id);
                  setPassword(item.pw);
                }}
                className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-xs text-slate-600 hover:bg-slate-50"
              >
                <span className="font-medium">{item.label}</span>
                <span className="text-slate-400">{item.id}</span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
