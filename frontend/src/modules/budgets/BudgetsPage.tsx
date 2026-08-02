import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { formatUsd, todayIso } from "../../shared/format";
import { humanRecordLabel } from "../../shared/recordLabels";
import type { Apu, Budget, Project, Unit } from "../../shared/types";
import {
  EmptyRows,
  Feedback,
  LoadingBlock,
} from "../../shared/components/Feedback";
import { PageHeader } from "../../shared/components/PageHeader";
import { StatusBadge } from "../../shared/components/StatusBadge";
import { BudgetEditor } from "./BudgetEditor";

export function BudgetsPage() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [projectId, setProjectId] = useState("");
  const [baseDate, setBaseDate] = useState(todayIso());
  const budgets = useQuery({
    queryKey: ["budgets"],
    queryFn: () => api.get<Budget[]>("/budgets"),
  });
  const projects = useQuery({
    queryKey: ["projects"],
    queryFn: () => api.get<Project[]>("/projects"),
  });
  const units = useQuery({
    queryKey: ["units"],
    queryFn: () => api.get<Unit[]>("/units"),
  });
  const apuList = useQuery({
    queryKey: ["apus"],
    queryFn: () => api.get<Apu[]>("/apus"),
  });
  const apuDetails = useQuery({
    queryKey: [
      "apus",
      "published-details",
      apuList.data?.map((apu) => apu.id).join(","),
    ],
    queryFn: () =>
      Promise.all(
        (apuList.data ?? []).map((apu) => api.get<Apu>(`/apus/${apu.id}`)),
      ),
    enabled: Boolean(apuList.data?.length),
  });
  const create = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.post<Budget>("/budgets", body),
    onSuccess: async (budget) => {
      setOpen(false);
      setSelected(budget.id);
      setProjectId("");
      setBaseDate(todayIso());
      await queryClient.invalidateQueries({ queryKey: ["budgets"] });
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({
      project_id: data.get("project_id"),
      name: data.get("name"),
      base_date: data.get("base_date"),
    });
  }
  const selectedBudget = budgets.data?.find((budget) => budget.id === selected);
  return (
    <section className="page-stack">
      <PageHeader
        index="05"
        title="Presupuestos"
        description="Compone rubros con APUs publicados, aplica ajustes en orden y congela cada revisión."
        actions={
          <button
            className="button primary"
            onClick={() => {
              setOpen((value) => !value);
              setProjectId("");
              setBaseDate(todayIso());
            }}
          >
            Nuevo presupuesto
          </button>
        }
      />
      {open ? (
        <form className="editor-panel form-grid" onSubmit={submit}>
          <div className="panel-title">
            <span>Nuevo presupuesto</span>
            <h2>Crear presupuesto</h2>
          </div>
          <label>
            Proyecto
            <select
              name="project_id"
              required
              value={projectId}
              onChange={(event) => {
                const nextProjectId = event.target.value;
                setProjectId(nextProjectId);
                const project = projects.data?.find((candidate) => candidate.id === nextProjectId);
                if (project) setBaseDate(project.base_date);
              }}
            >
              <option value="">Selecciona…</option>
              {projects.data?.map((project) => (
                <option key={project.id} value={project.id}>
                  {humanRecordLabel("Proyecto", project.display_number)} · {project.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Nombre
            <input name="name" placeholder="Presupuesto general" required />
          </label>
          <label>
            Fecha base
            <input
              name="base_date"
              type="date"
              value={baseDate}
              onChange={(event) => setBaseDate(event.target.value)}
              required
            />
          </label>
          <Feedback error={create.error} />
          <div className="form-actions span-2">
            <button
              type="button"
              className="button ghost"
              onClick={() => setOpen(false)}
            >
              Cancelar
            </button>
            <button className="button primary">Crear presupuesto</button>
          </div>
        </form>
      ) : null}
      <div className="budget-workspace">
        <aside className="budget-index table-panel">
          <div className="table-title">
            <div>
              <span>Expedientes</span>
              <h2>Presupuestos</h2>
            </div>
            <strong>{budgets.data?.length ?? 0}</strong>
          </div>
          {budgets.isLoading ? (
            <LoadingBlock />
          ) : budgets.data?.length ? (
            <div className="record-list">
              {budgets.data.map((budget) => (
                <button
                  key={budget.id}
                  className={selected === budget.id ? "active" : ""}
                  onClick={() => setSelected(budget.id)}
                >
                  <span className="code-cell">
                    {humanRecordLabel("Presupuesto", budget.display_number)} · Revisión {budget.revision_number}
                  </span>
                  <strong>{budget.name}</strong>
                  <span className="record-total">
                    {formatUsd(budget.total_cents)}
                  </span>
                  <StatusBadge status={budget.status} />
                </button>
              ))}
            </div>
          ) : (
            <EmptyRows>Crea el primer presupuesto del proyecto.</EmptyRows>
          )}
        </aside>
        <section className="table-panel budget-detail">
          {selectedBudget ? (
            <BudgetEditor
              key={`${selectedBudget.id}:${selectedBudget.status}:${selectedBudget.row_version}`}
              initialBudget={selectedBudget}
              apus={apuDetails.data ?? []}
              units={units.data ?? []}
              onChanged={(updated) => {
                setSelected(updated.id);
                void queryClient.invalidateQueries({ queryKey: ["budgets"] });
              }}
            />
          ) : (
            <div className="detail-empty">
              <span className="coordinate">Presupuestos del proyecto</span>
              <h2>Selecciona un presupuesto</h2>
              <p>Administra rubros, partidas, ajustes y exportación.</p>
            </div>
          )}
        </section>
      </div>
    </section>
  );
}
