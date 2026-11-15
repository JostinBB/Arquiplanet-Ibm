import { formatUsd } from "../../shared/format";
import type { CurvePoint } from "../../shared/types";

function path(points: CurvePoint[], field: "pv_cents" | "ev_cents" | "ac_cents", max: number) {
  if (!points.length) return "";
  return points.map((point, index) => `${index ? "L" : "M"} ${20 + index * (360 / Math.max(1, points.length - 1))} ${180 - (point[field] / max) * 150}`).join(" ");
}

export function SCurveChart({ points }: { points: CurvePoint[] }) {
  if (!points.length) return <div className="empty-rows">Aún no hay datos suficientes para dibujar la curva S.</div>;
  const maximum = Math.max(1, ...points.flatMap((point) => [point.pv_cents, point.ev_cents, point.ac_cents]));
  return <section className="s-curve-panel"><div className="table-title"><div><span>Acumulado por semana</span><h2>Curva S</h2></div></div><div className="s-curve-legend"><span className="pv">Planificado (PV)</span><span className="ev">Ganado (EV)</span><span className="ac">Real (AC)</span></div><svg viewBox="0 0 400 200" role="img" aria-label="Curva S de costos acumulados"><path className="grid" d="M20 30H380 M20 80H380 M20 130H380 M20 180H380" /><path className="pv" d={path(points, "pv_cents", maximum)} /><path className="ev" d={path(points, "ev_cents", maximum)} /><path className="ac" d={path(points, "ac_cents", maximum)} /></svg><div className="table-scroll"><table><caption>Datos accesibles de la curva S</caption><thead><tr><th>Semana</th><th>Planificado</th><th>Ganado</th><th>Real</th></tr></thead><tbody>{points.map((point) => <tr key={point.on_date}><td>{point.on_date}</td><td>{formatUsd(point.pv_cents)}</td><td>{formatUsd(point.ev_cents)}</td><td>{formatUsd(point.ac_cents)}</td></tr>)}</tbody></table></div></section>;
}
