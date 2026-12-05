import { Link, NavLink, Outlet, useNavigate, useNavigation } from "react-router";

import { useAuth } from "../../auth/AuthContext";

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-2 text-sm ${isActive ? "text-indigo-700" : "text-slate-600 hover:text-slate-900"}`;

export function RootLayout() {
  const { status, user, logout } = useAuth();
  const navigate = useNavigate();
  // Lazy pages download on first visit; show progress instead of a frozen screen meanwhile.
  const loading = useNavigation().state === "loading";

  return (
    <div className="flex min-h-screen flex-col">
      {loading && (
        <div
          role="progressbar"
          aria-label="Loading page"
          className="fixed inset-x-0 top-0 z-50 h-0.5 animate-pulse bg-indigo-500"
        />
      )}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Link to="/" className="flex items-center gap-2 text-lg font-bold text-slate-900">
            <span
              aria-hidden="true"
              className="flex h-7 w-7 items-center justify-center rounded-md bg-indigo-600 text-sm text-white"
            >
              B
            </span>
            BookEase
          </Link>
          <nav className="flex flex-1 items-center gap-1">
            <NavLink to="/" end className={linkClass}>
              Discover
            </NavLink>
            {status === "authenticated" && (
              <NavLink to="/dashboard" className={linkClass}>
                Dashboard
              </NavLink>
            )}
          </nav>
          <div className="flex items-center gap-1">
            {status === "authenticated" && user && (
              <>
                <NavLink to="/appointments" className={linkClass}>
                  My appointments
                </NavLink>
                <NavLink to="/account" className={linkClass}>
                  {user.full_name}
                </NavLink>
                <button
                  type="button"
                  className="rounded-md px-3 py-2 text-sm text-slate-600 hover:text-slate-900"
                  onClick={async () => {
                    await logout();
                    navigate("/");
                  }}
                >
                  Log out
                </button>
              </>
            )}
            {status === "anonymous" && (
              <>
                <NavLink to="/login" className={linkClass}>
                  Log in
                </NavLink>
                <Link
                  to="/register"
                  className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
                >
                  Sign up
                </Link>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="border-t border-slate-200 py-4 text-center text-xs text-slate-500">
        BookEase ·{" "}
        <Link to="/status" className="hover:underline">
          System status
        </Link>
      </footer>
    </div>
  );
}
