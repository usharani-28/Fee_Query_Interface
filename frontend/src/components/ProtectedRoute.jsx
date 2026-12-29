import { Navigate, Outlet, useLocation } from "react-router-dom";
import { ROLE_HOME, useAuth } from "../context/AuthContext";
import { LoadingState } from "./ui";

export default function ProtectedRoute({ role }) {
  const { token, user, initializing } = useAuth();
  const location = useLocation();

  if (initializing) {
    return (
      <div className="fqa-fullscreen-state">
        <LoadingState label="Restoring your session..." />
      </div>
    );
  }
  if (!token || !user) {
    return <Navigate to={`/${role}/login`} replace state={{ from: location.pathname }} />;
  }
  if (user.role !== role) {
    return <Navigate to={ROLE_HOME[user.role] || "/"} replace />;
  }
  return <Outlet />;
}
