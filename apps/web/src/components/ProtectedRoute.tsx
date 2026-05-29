import { Navigate, useLocation } from "react-router-dom";
import { useAuthStore } from "@/store/auth";

interface Props {
  children: React.ReactNode;
}

export function ProtectedRoute({ children }: Props): JSX.Element {
  const isAuth = useAuthStore((s) => Boolean(s.access_token));
  const location = useLocation();
  if (!isAuth) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <>{children}</>;
}
