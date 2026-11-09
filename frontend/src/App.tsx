import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "./components/layout/app-shell";
import { Spinner } from "./components/ui/misc";
import { useAuth } from "./lib/auth";
import { LoginPage } from "./pages/login";
import { MonitoringPage } from "./pages/monitoring";
import { ProjectPage } from "./pages/project";
import { ProjectsPage } from "./pages/projects";
import { RegisterPage } from "./pages/register";
import { SettingsPage } from "./pages/settings";

const DashboardPage = lazy(() =>
  import("./pages/dashboard").then((module) => ({ default: module.DashboardPage })),
);

function ProtectedRoute() {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Spinner className="h-6 w-6" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <Outlet />;
}

function NotFoundPage() {
  return (
    <div className="flex flex-col items-center justify-center py-24 text-center">
      <p className="text-5xl font-semibold tracking-tight text-slate-900">404</p>
      <p className="mt-2 text-sm text-slate-500">Aradığınız sayfa bulunamadı.</p>
      <a href="/dashboard" className="mt-5 text-sm font-medium text-indigo-600 hover:text-indigo-700">
        Panele dön
      </a>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/dashboard"
            element={
              <Suspense
                fallback={
                  <div className="flex justify-center py-24">
                    <Spinner className="h-6 w-6" />
                  </div>
                }
              >
                <DashboardPage />
              </Suspense>
            }
          />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/:projectId" element={<ProjectPage />} />
          <Route path="/monitoring" element={<MonitoringPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
