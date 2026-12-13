import { Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function signOut() {
    logout();
    navigate("/login");
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 bg-white">
        <div>
          <p className="text-base font-bold tracking-tight text-slate-900">Counselor AI</p>
          <p className="text-[11px] text-slate-400">Call analysis workspace</p>
        </div>
        <button onClick={signOut} className="text-xs font-medium text-slate-500 hover:text-slate-800">
          Sign out
        </button>
      </div>

      <main className="flex-1 bg-slate-50 p-6">
        <div className="mx-auto max-w-2xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
