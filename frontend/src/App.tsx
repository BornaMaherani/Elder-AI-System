import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LoginPage } from "./pages/LoginPage";
import {
  CaregiverDashboard,
  CenterManagerDashboard,
  FamilyDashboard,
} from "./pages/RoleDashboards";

function RootRedirect() {
  const { user, token } = useAuth();
  if (!token || !user) {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={`/dashboard/${user.role}`} replace />;
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<RootRedirect />} />
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/dashboard/family"
            element={
              <ProtectedRoute allowedRoles={["family"]}>
                <FamilyDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/caregiver"
            element={
              <ProtectedRoute allowedRoles={["caregiver"]}>
                <CaregiverDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard/center_manager"
            element={
              <ProtectedRoute allowedRoles={["center_manager"]}>
                <CenterManagerDashboard />
              </ProtectedRoute>
            }
          />
          <Route path="*" element={<RootRedirect />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
