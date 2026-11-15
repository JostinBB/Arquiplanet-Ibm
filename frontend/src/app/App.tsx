import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { queryClient } from "./queryClient";
import { ProjectFilesRoute } from "../modules/documents/ProjectFilesPage";
import { AppShell } from "../shared/components/AppShell";
import { ProjectsPage } from "../modules/projects/ProjectsPage";
import { ProjectDashboardRoute } from "../modules/projects/ProjectDashboard";
import { ResourcesPage } from "../modules/resources/ResourcesPage";
import { ApusPage } from "../modules/apus/ApusPage";
import { BudgetsPage } from "../modules/budgets/BudgetsPage";
import { AuditPage } from "../modules/audit/AuditPage";
import { InventoryPage } from "../modules/inventory/InventoryPage";
import { SchedulesPage } from "../modules/schedules/SchedulesPage";
import { ExecutionPage } from "../modules/execution/ExecutionPage";
import { AnalyticsPage } from "../modules/analytics/AnalyticsPage";

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<Navigate to="/projects" replace />} />
            <Route path="projects" element={<ProjectsPage />} />
            <Route path="projects/:projectId/files" element={<ProjectFilesRoute />} />
            <Route path="projects/:projectId" element={<ProjectDashboardRoute />} />
            <Route path="resources" element={<ResourcesPage />} />
            <Route path="prices" element={<ResourcesPage pricesOnly />} />
            <Route path="apus" element={<ApusPage />} />
            <Route path="budgets" element={<BudgetsPage />} />
            <Route path="schedules" element={<SchedulesPage />} />
            <Route path="execution" element={<ExecutionPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="audit" element={<AuditPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
