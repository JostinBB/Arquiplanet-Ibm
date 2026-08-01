import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { queryClient } from "./queryClient";
import { AppShell } from "../shared/components/AppShell";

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
            <Route path="projects" element={<Placeholder title="Proyectos" note="Obras, ubicación y fecha base." />} />
            <Route path="resources" element={<Placeholder title="Recursos" note="Materiales, mano de obra y equipos." />} />
            <Route path="prices" element={<Placeholder title="Precios" note="Historial por proveedor y ubicación." />} />
            <Route path="apus" element={<Placeholder title="APUs" note="Análisis de precios unitarios versionados." />} />
            <Route path="budgets" element={<Placeholder title="Presupuestos" note="Rubros, ajustes y costo total." />} />
            <Route path="audit" element={<Placeholder title="Historial" note="Trazabilidad completa del sistema." />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
