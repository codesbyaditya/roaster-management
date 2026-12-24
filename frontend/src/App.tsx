import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { ToastProvider } from "@/components/ToastProvider";
import { AppLayout } from "@/layouts/AppLayout";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { EmployeesPage } from "@/pages/EmployeesPage";
import { PodsPage } from "@/pages/PodsPage";
import { BrandsPage } from "@/pages/BrandsPage";
import { ProcessesPage } from "@/pages/ProcessesPage";
import { AssignmentsPage } from "@/pages/AssignmentsPage";
import { MonthlyRosterPage } from "@/pages/MonthlyRosterPage";
import { LeavesPage } from "@/pages/LeavesPage";
import { ConflictsPage } from "@/pages/ConflictsPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SettingsPage } from "@/pages/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

function AuthenticatedRoutes() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying session...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/employees" element={<EmployeesPage />} />
          <Route path="/pods" element={<PodsPage />} />
          <Route path="/brands" element={<BrandsPage />} />
          <Route path="/processes" element={<ProcessesPage />} />
          <Route path="/assignments" element={<AssignmentsPage />} />
          <Route path="/roster" element={<MonthlyRosterPage />} />
          <Route path="/leaves" element={<LeavesPage />} />
          <Route path="/conflicts" element={<ConflictsPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ToastProvider>
          <AuthenticatedRoutes />
        </ToastProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
