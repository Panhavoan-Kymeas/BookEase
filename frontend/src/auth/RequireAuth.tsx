import { Navigate, Outlet, useLocation } from "react-router";

import { Spinner } from "../components/ui/Spinner";
import { useAuth } from "./AuthContext";

/** Route guard: renders children only for authenticated users, otherwise redirects to login. */
export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === "loading") return <Spinner />;
  if (status === "anonymous") {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <Outlet />;
}
