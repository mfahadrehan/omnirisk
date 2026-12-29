import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import type { Role } from "../api";
import { Loading } from "../components/StateBox";
import { useAuth } from "./AuthContext";
import { homeFor } from "./roles";

// Not logged in -> /login (remembering where the person wanted to go).
// Wrong role -> that role's own home page. The backend enforces the same rules; this only saves a dead end.
export default function RequireAuth({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, status } = useAuth();
  const location = useLocation();
  if (status === "loading") return <div className="page"><Loading text="Checking your session..." /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to={homeFor(user.role)} replace />;
  return <>{children}</>;
}
