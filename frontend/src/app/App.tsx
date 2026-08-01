import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { queryClient } from "./queryClient";
import { AppShell } from "../shared/components/AppShell";
import { ProjectsPage } from "../modules/projects/ProjectsPage";
import { ResourcesPage } from "../modules/resources/ResourcesPage";

function Placeholder({ title, note }: { title: string; note: string }) {
  return (
    <section className="page-stack">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Banco técnico / 2026</p>
          <h1>{title}</h1>
          <p>{note}</p>
        </div>
      </header>
      <div className="empty-state">
        <span className="coordinate">AP · 00</span>
        <h2>Módulo listo para datos</h2>
        <p>El registro se conectará con la API auditable en el siguiente bloque.</p>
      </div>
    </section>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<Navigate to="/projects" replace />} />
            <Route path="projects" element={<ProjectsPage />} />
            <Route path="resources" element={<ResourcesPage />} />
            <Route path="prices" element={<ResourcesPage pricesOnly />} />
            <Route path="apus" element={<Placeholder title="APUs" note="Análisis de precios unitarios versionados." />} />
            <Route path="budgets" element={<Placeholder title="Presupuestos" note="Rubros, ajustes y costo total." />} />
            <Route path="audit" element={<Placeholder title="Historial" note="Trazabilidad completa del sistema." />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
