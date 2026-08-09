import type { ScheduleActivity } from "../../shared/types";
import { formatDecimalString, formatUsd } from "../../shared/format";

export interface ActivityDraft {
  activity: ScheduleActivity;
  selected: boolean;
  entryStatus: "worked" | "started" | "completed" | "suspended" | "not_worked";
  quantity: string;
  hours: string;
  crew: string;
  remainingDays: string;
  notes: string;
}

export interface CostDraft {
  category: "labor" | "equipment" | "transport" | "subcontract" | "extra";
  activityId: string;
  budgetItemId: string;
  description: string;
  quantity: string;
  unitCostCents: number;
  reference: string;
}

export function DailyReportSummary({ date, responsible, weather, activities, costs }: {
  date: string; responsible: string; weather: string; activities: ActivityDraft[]; costs: CostDraft[];
}) {
  const selected = activities.filter((item) => item.selected);
  const totalCosts = costs.reduce((total, cost) => total + cost.unitCostCents, 0);
  return <section className="daily-review" aria-label="Resumen antes de publicar">
    <div className="daily-review-head"><span>Revisión final</span><strong>{date}</strong></div>
    <dl className="daily-facts"><div><dt>Responsable</dt><dd>{responsible}</dd></div><div><dt>Clima</dt><dd>{weather}</dd></div><div><dt>Actividades</dt><dd>{selected.length}</dd></div><div><dt>Costos añadidos</dt><dd>{formatUsd(totalCosts)}</dd></div></dl>
    <div className="daily-review-list">{selected.map((item) => <article key={item.activity.id}><strong>{item.activity.name}</strong><span>{formatDecimalString(item.quantity)} ejecutado · {formatDecimalString(item.hours)} h · {item.crew || "0"} personas</span></article>)}</div>
    <p className="official-note"><strong>Al publicar, este registro queda oficial.</strong> Si luego cambia un dato, se crea una corrección y se conserva el original.</p>
  </section>;
}
