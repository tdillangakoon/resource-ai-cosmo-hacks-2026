import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Loading } from "./ui";

export function RequireAuth({ children, platformAdmin }: { children: ReactNode; platformAdmin?: boolean }) {
  const { user, loading, isPlatformAdmin } = useAuth();
  const loc = useLocation();
  if (loading) return <Loading />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (platformAdmin && !isPlatformAdmin) return <Navigate to="/" replace />;
  return <>{children}</>;
}
