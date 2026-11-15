import { NavLink, Outlet } from "react-router-dom";

const navigation = [
  ["01", "Proyectos", "/projects"],
  ["02", "Recursos", "/resources"],
  ["03", "Precios", "/prices"],
  ["04", "APUs", "/apus"],
  ["05", "Presupuestos", "/budgets"],
  ["06", "Cronograma", "/schedules"],
  ["07", "Ejecución", "/execution"],
  ["08", "Almacén", "/inventory"],
  ["09", "Analítica", "/analytics"],
  ["10", "Historial", "/audit"],
] as const;

export function AppShell() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <span className="brand-mark" aria-hidden="true">A·P</span>
          <div>
            <strong>ARQUIPLANET</strong>
            <small>COSTOS / CUENCA</small>
          </div>
        </div>
        <nav aria-label="Módulos principales">
          {navigation.map(([index, label, to]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "active" : undefined)}>
              <span>{index}</span>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span className="status-dot" /> API local
          <small>USD · centavos exactos</small>
        </div>
      </aside>
      <div className="workspace">
        <header className="context-bar">
          <div>
            <span className="context-label">Mesa técnica</span>
            <strong>Arquiplanet Costos</strong>
          </div>
          <div className="context-meta">
            <span>Cuenca · Ecuador</span>
            <span>local-admin</span>
          </div>
        </header>
        <main className="workspace-main"><Outlet /></main>
      </div>
    </div>
  );
}
