import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { Workspace } from "./components/Workspace";
import { ErrorState, Loading } from "./components/ui";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AccountPage, LoginPage, WelcomePage } from "./pages/LoginPage";
import { CaregiverDashboard, CenterManagerDashboard, FamilyDashboard } from "./pages/RoleDashboards";
import { ProfileEditor, ProfilePage, ProfilesPage } from "./pages/ProfilesPage";
import { TaskEditor, TaskPage, TasksPage } from "./pages/TasksPage";
import { PublicCaregiverPage, RequestEditor, RequestPage, RequestsPage, SearchPage } from "./pages/RequestsPage";
import { AvailabilityPage, DirectoryPage, ManagerCaregiverEditor, ManagerCaregiverPage, SchedulePage } from "./pages/CaregiversPage";
import "./App.css";

function ApplicationRoutes() {
  const { restoring, restoredError, retry, logout, user } = useAuth();
  if (restoring) return <main className="auth-wrap auth-page"><Loading /></main>;
  if (restoredError) return <main className="auth-wrap auth-page auth-panel">
    <h1>بازیابی حساب کاربری</h1><ErrorState error={restoredError} retry={retry} />
    <button className="btn secondary" onClick={logout}>بازگشت به صفحهٔ عمومی</button>
  </main>;
  return <Routes>
    <Route path="/" element={<WelcomePage />} />
    <Route path="/login" element={<LoginPage key="login" />} />
    <Route path="/register" element={<LoginPage key="register" registration />} />
    <Route path="/dashboard/family" element={<ProtectedRoute allowedRoles={["family"]}><Workspace /></ProtectedRoute>}>
      <Route index element={<FamilyDashboard />} />
      <Route path="profiles" element={<ProfilesPage />} />
      <Route path="profiles/new" element={<ProfileEditor />} />
      <Route path="profiles/:id" element={<ProfilePage />} />
      <Route path="profiles/:id/edit" element={<ProfileEditor />} />
      <Route path="tasks" element={<TasksPage />} />
      <Route path="tasks/new" element={<TaskEditor />} />
      <Route path="tasks/:id" element={<TaskPage />} />
      <Route path="tasks/:id/edit" element={<TaskEditor />} />
      <Route path="services" element={<SearchPage />} />
      <Route path="services/:id" element={<PublicCaregiverPage />} />
      <Route path="services/:id/request" element={<RequestEditor />} />
      <Route path="requests" element={<RequestsPage />} />
      <Route path="requests/:id" element={<RequestPage />} />
      <Route path="account" element={<AccountPage />} />
    </Route>
    <Route path="/dashboard/caregiver" element={<ProtectedRoute allowedRoles={["caregiver"]}><Workspace /></ProtectedRoute>}>
      <Route index element={<CaregiverDashboard />} />
      <Route path="tasks" element={<TasksPage />} />
      <Route path="tasks/new" element={<TaskEditor />} />
      <Route path="tasks/:id" element={<TaskPage />} />
      <Route path="tasks/:id/edit" element={<TaskEditor />} />
      <Route path="requests" element={<RequestsPage />} />
      <Route path="requests/:id" element={<RequestPage />} />
      <Route path="schedule" element={<SchedulePage self />} />
      <Route path="availability" element={<AvailabilityPage self />} />
      <Route path="account" element={<AccountPage />} />
    </Route>
    <Route path="/dashboard/center_manager" element={<ProtectedRoute allowedRoles={["center_manager"]}><Workspace /></ProtectedRoute>}>
      <Route index element={<CenterManagerDashboard />} />
      <Route path="caregivers" element={<DirectoryPage />} />
      <Route path="caregivers/new" element={<ManagerCaregiverEditor />} />
      <Route path="caregivers/:id" element={<ManagerCaregiverPage />} />
      <Route path="caregivers/:id/edit" element={<ManagerCaregiverEditor />} />
      <Route path="caregivers/:id/availability" element={<AvailabilityPage />} />
      <Route path="requests" element={<RequestsPage />} />
      <Route path="requests/:id" element={<RequestPage />} />
      <Route path="schedules" element={<DirectoryPage schedule />} />
      <Route path="schedules/:id" element={<SchedulePage />} />
      <Route path="account" element={<AccountPage />} />
    </Route>
    <Route path="*" element={<main className="auth-wrap auth-page"><section className="auth-panel">
      <h1>صفحه پیدا نشد</h1><Link className="btn primary" to={user ? `/dashboard/${user.role}` : "/"}>بازگشت به خانه</Link>
    </section></main>} />
  </Routes>;
}

export function App() {
  return <AuthProvider><BrowserRouter><ApplicationRoutes /></BrowserRouter></AuthProvider>;
}

export default App;
