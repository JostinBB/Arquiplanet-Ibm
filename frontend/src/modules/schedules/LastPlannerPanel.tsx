import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../shared/api";
import { Feedback } from "../../shared/components/Feedback";
import { formatDecimalString, normalizeDecimal, todayIso } from "../../shared/format";
import type {
  Schedule,
  ScheduleCommitment,
  SchedulePpc,
  ScheduleWeeklyPlan,
} from "../../shared/types";

const failureReasons = [
  ["materiales", "Materiales"],
  ["mano_de_obra", "Mano de obra"],
  ["equipos", "Equipos"],
  ["informacion", "Información"],
  ["prerrequisito", "Prerrequisito"],
  ["clima", "Clima"],
  ["calidad", "Calidad"],
  ["otro", "Otro"],
] as const;

function firstPlanId(plans: ScheduleWeeklyPlan[]): string {
  return plans.find(() => true)?.id ?? "";
}

export function LastPlannerPanel({ schedule }: { schedule: Schedule }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["schedules"] });
  const [selectedPlanId, setSelectedPlanId] = useState(() => firstPlanId(schedule.weekly_plans));
  const [createdPlans, setCreatedPlans] = useState<ScheduleWeeklyPlan[]>([]);
  const [lockedPlan, setLockedPlan] = useState<string | null>(null);
  const [failureReasonByCommitment, setFailureReasonByCommitment] = useState<Record<string, string>>({});
  const [validationError, setValidationError] = useState<Error | null>(null);

  const plans = [...schedule.weekly_plans, ...createdPlans.filter((created) => !schedule.weekly_plans.some((item) => item.id === created.id))];
  const currentPlan = plans.find((item) => item.id === selectedPlanId)
    ?? plans.find(() => true);
  const ppc = useQuery({
    queryKey: ["schedule-ppc", schedule.id],
    queryFn: () => api.get<SchedulePpc[]>(`/schedules/${schedule.id}/ppc`),
  });
  const currentPpc = ppc.data?.find((item) => item.weekly_plan_id === currentPlan?.id);

  const constraint = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post(`/schedules/${schedule.id}/constraints`, body),
    onSuccess: refresh,
  });
  const release = useMutation({
    mutationFn: (id: string) => api.patch(`/schedules/${schedule.id}/constraints/${id}`, { status: "released", released_on: todayIso() }),
    onSuccess: refresh,
  });
  const plan = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.post<ScheduleWeeklyPlan>(`/schedules/${schedule.id}/weekly-plans`, body),
    onSuccess: (created) => {
      if (created?.id) {
        setCreatedPlans((current) => [...current.filter((item) => item.id !== created.id), created]);
        setSelectedPlanId(created.id);
      }
      void refresh();
    },
  });
  const commitment = useMutation({
    mutationFn: ({ planId, body }: { planId: string; body: Record<string, unknown> }) => api.post(`/schedules/${schedule.id}/weekly-plans/${planId}/commitments`, body),
    onSuccess: refresh,
  });
  const withdrawCommitment = useMutation({
    mutationFn: (id: string) => api.delete(`/schedules/${schedule.id}/commitments/${id}`),
    onSuccess: refresh,
  });
  const lock = useMutation({
    mutationFn: (planId: string) => api.post(`/schedules/${schedule.id}/weekly-plans/${planId}/lock`),
    onSuccess: (_, planId) => {
      setLockedPlan(planId);
      void refresh();
    },
  });
  const updateCommitment = useMutation({
    mutationFn: ({ item, status, failureReason }: { item: ScheduleCommitment; status: "completed" | "not_completed"; failureReason?: string }) => api.patch(`/schedules/${schedule.id}/commitments/${item.id}`, { status, failure_reason: status === "not_completed" ? failureReason ?? "materiales" : null, notes: null }),
    onSuccess: async () => {
      await Promise.all([
        refresh(),
        queryClient.invalidateQueries({ queryKey: ["schedule-ppc", schedule.id] }),
      ]);
    },
  });
  const draftMutationPending = commitment.isPending || withdrawCommitment.isPending || lock.isPending;

  function createConstraint(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    constraint.mutate({
      activity_id: data.get("activity_id"),
      constraint_type: data.get("constraint_type"),
      description: data.get("description"),
      responsible: data.get("responsible"),
      required_by: data.get("required_by"),
    });
  }

  function createPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    plan.mutate({ week_start: data.get("week_start"), notes: null });
  }

  function addCommitment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      const rawQuantity = String(data.get("committed_quantity") ?? "");
      setValidationError(null);
      commitment.mutate({
        planId: String(data.get("plan_id")),
        body: {
          activity_id: data.get("activity_id"),
          committed_quantity: rawQuantity ? normalizeDecimal(rawQuantity) : null,
          notes: null,
        },
      });
    } catch (error) {
      setValidationError(error instanceof Error ? error : new Error("Revisa la cantidad comprometida."));
    }
  }

  function releaseConstraint(id: string, description: string) {
    if (window.confirm(`¿Confirmas que la restricción “${description}” ya está liberada?`)) release.mutate(id);
  }

  function lockPlan(planId: string) {
    if (window.confirm("Al bloquear el plan ya no podrás retirar ni añadir compromisos. ¿Deseas continuar?")) lock.mutate(planId);
  }

  const activityName = (id: string) => schedule.activities.find((item) => item.id === id)?.name ?? "Actividad";

  return <div className="schedule-stack">
    <div className="ppc-strip">
      <label>Plan semanal activo
        <select value={currentPlan?.id ?? ""} onChange={(event) => setSelectedPlanId(event.target.value)}>
          {plans.map((item) => <option key={item.id} value={item.id}>
            Semana del {item.week_start} · {item.status === "locked" ? "Bloqueado" : "Borrador"}
          </option>)}
        </select>
      </label>
      <span>Confiabilidad semanal</span>
      {ppc.isPending
        ? <span role="status">Cargando PPC…</span>
        : !ppc.error
          ? <strong>{currentPpc?.ppc_percent == null ? "PPC sin cierre" : `PPC ${formatDecimalString(currentPpc.ppc_percent, { minimumFractionDigits: 2 })}%`}</strong>
          : null}
      {!ppc.isPending && ppc.error ? <><Feedback error={ppc.error} /><button type="button" className="button ghost" onClick={() => void ppc.refetch()} disabled={ppc.isFetching}>Reintentar PPC</button></> : null}
    </div>

    <section className="schedule-ppc-history" role="region" aria-label="Historial PPC">
      <h3>Historial PPC</h3>
      {!ppc.isPending && ppc.data?.length
        ? <ul>{ppc.data.map((item) => <li key={item.weekly_plan_id}>
          <span>Semana del {item.week_start}</span>
          <strong>{item.ppc_percent == null ? "Sin cierre" : `${formatDecimalString(item.ppc_percent, { minimumFractionDigits: 2 })}%`}</strong>
        </li>)}</ul>
        : !ppc.isPending && !ppc.error ? <p className="schedule-note">El historial aparecerá cuando cierres compromisos de un plan bloqueado.</p> : null}
    </section>

    <div className="schedule-editor-grid">
      <form className="editor-panel schedule-form" onSubmit={createConstraint} aria-label="Crear restricción">
        <h3>Nueva restricción</h3>
        <label>Actividad<select name="activity_id">{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Tipo<input name="constraint_type" required placeholder="Materiales, permiso…" /></label>
        <label>Descripción<input name="description" required /></label>
        <label>Responsable<input name="responsible" required /></label>
        <label>Fecha requerida<input name="required_by" type="date" required /></label>
        <button className="button primary" disabled={constraint.isPending}>Crear restricción</button>
        <Feedback error={constraint.error} />
      </form>
      <form className="editor-panel schedule-form" onSubmit={createPlan} aria-label="Crear plan de 6 semanas">
        <h3>Nueva ventana</h3>
        <label>Inicio del plan (lunes)<input name="week_start" type="date" required /></label>
        <button className="button primary" disabled={plan.isPending}>Crear plan de 6 semanas</button>
        <Feedback error={plan.error} />
      </form>
    </div>

    <div className="table-panel">
      <div className="table-title"><div><span>Preparación</span><h2>Restricciones</h2></div></div>
      {schedule.constraints.length ? <div className="table-scroll"><table><thead><tr><th>Actividad</th><th>Restricción</th><th>Responsable</th><th>Fecha</th><th>Acción</th></tr></thead><tbody>
        {schedule.constraints.map((item) => <tr key={item.id}><td>{activityName(item.activity_id)}</td><td><strong>{item.description}</strong><small>{item.constraint_type}</small></td><td>{item.responsible}</td><td>{item.required_by}</td><td>{item.status === "open" ? <button type="button" className="text-button inventory-action-button" onClick={() => releaseConstraint(item.id, item.description)} disabled={release.isPending}>Liberar {item.description}</button> : "Liberada"}</td></tr>)}
      </tbody></table></div> : <p className="schedule-note">No hay restricciones abiertas. Añade las condiciones que deben liberarse antes de comprometer.</p>}
      <Feedback error={release.error} />
    </div>

    {currentPlan ? <>
      <form className="editor-panel schedule-form schedule-commitment-form" onSubmit={addCommitment} aria-label="Añadir compromiso">
        <h3>Comprometer trabajo · {currentPlan.week_start} a {currentPlan.window_end}</h3>
        <input type="hidden" name="plan_id" value={currentPlan.id} />
        <label>Actividad comprometida<select name="activity_id">{schedule.activities.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Cantidad comprometida<input name="committed_quantity" inputMode="decimal" /></label>
        <button className="button primary" disabled={currentPlan.status === "locked" || lockedPlan === currentPlan.id || draftMutationPending}>Añadir compromiso</button>
        <button type="button" className="button copper" onClick={() => lockPlan(currentPlan.id)} disabled={currentPlan.status === "locked" || lockedPlan === currentPlan.id || draftMutationPending}>Bloquear plan</button>
        <Feedback error={validationError ?? commitment.error ?? lock.error} />
      </form>
      <div className="table-panel"><div className="table-scroll"><table><thead><tr><th>Compromiso</th><th>Cantidad</th><th>Estado</th><th>Resultado</th></tr></thead><tbody>
        {currentPlan.commitments.map((item) => <tr key={item.id}>
          <td>{activityName(item.activity_id)}</td>
          <td>{item.committed_quantity == null ? "Sin cantidad" : formatDecimalString(item.committed_quantity)}</td>
          <td>{item.status === "planned" ? "Comprometido" : item.status === "completed" ? "Cumplido" : item.status === "withdrawn" ? "Retirado" : "No cumplido"}</td>
          <td>{(currentPlan.status === "locked" || lockedPlan === currentPlan.id) && item.status === "planned"
            ? <div className="commitment-actions"><button type="button" className="button ghost" aria-label={`Marcar cumplido ${activityName(item.activity_id)}`} onClick={() => updateCommitment.mutate({ item, status: "completed" })} disabled={updateCommitment.isPending}>Marcar cumplido</button><label>Causa de incumplimiento para {activityName(item.activity_id)}<select value={failureReasonByCommitment[item.id] ?? "materiales"} onChange={(event) => setFailureReasonByCommitment((current) => ({ ...current, [item.id]: event.target.value }))}>{failureReasons.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><button type="button" className="button ghost danger-text" aria-label={`Marcar no cumplido ${activityName(item.activity_id)}`} onClick={() => updateCommitment.mutate({ item, status: "not_completed", failureReason: failureReasonByCommitment[item.id] ?? "materiales" })} disabled={updateCommitment.isPending}>Marcar no cumplido</button></div>
            : currentPlan.status === "locked" || lockedPlan === currentPlan.id ? "Resultado registrado"
            : <div className="commitment-actions"><span>Bloquea el plan para registrar resultado</span><button type="button" className="button ghost danger-text" onClick={() => withdrawCommitment.mutate(item.id)} disabled={draftMutationPending} aria-label={`Retirar compromiso ${activityName(item.activity_id)}`}>Retirar</button></div>}</td>
        </tr>)}
      </tbody></table></div><Feedback error={updateCommitment.error ?? withdrawCommitment.error} /></div>
    </> : <p className="schedule-note">Crea una ventana que empiece en lunes para añadir compromisos.</p>}
  </div>;
}
