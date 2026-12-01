import type { ReactElement } from "react";
import { Link, Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import type { UserRole } from "../types/api";

export function ProtectedRoute({ allowedRoles, children }: { allowedRoles: UserRole[]; children: ReactElement }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (!allowedRoles.includes(user.role)) {
    return <main className="auth-wrap auth-page"><section className="auth-panel">
      <h1>دسترسی محدود است</h1><p>حساب شما اجازهٔ دسترسی به این صفحه را ندارد.</p>
      <Link className="btn primary" to={`/dashboard/${user.role}`}>بازگشت به خانه</Link>
    </section></main>;
  }
  return children;
}
