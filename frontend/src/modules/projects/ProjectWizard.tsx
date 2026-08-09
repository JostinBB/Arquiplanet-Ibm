import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";

import { ClientQuickCreate } from "../clients/ClientQuickCreate";
import { LocationSearch } from "../locations/LocationSearch";
import { TemplatePicker } from "../templates/TemplatePicker";
import { api } from "../../shared/api";
import { normalizeDecimal } from "../../shared/format";
import type {
  Client,
  ClientCreate,
  LocationSearchResult,
  ProjectOnboardingResult,
  ProjectTemplate,
  ProjectType,
} from "../../shared/types";
import { Feedback, LoadingBlock } from "../../shared/components/Feedback";
import { getRememberedLocation, rememberLocation } from "./lastLocation";
import { initialProjectDraft, onboardingPayload, type ProjectDraft } from "./projectDraft";


const STEPS = ["Proyecto", "Ubicación", "Características", "Presupuesto"];

type Props = {
  onCancel: () => void;
  onCreated: (result: ProjectOnboardingResult) => void;
};

type FormProps = Props & {
  clients: Client[];
  projectTypes: ProjectType[];
  defaultLocation: LocationSearchResult;
};

function ProjectWizardForm({ clients, projectTypes, defaultLocation, onCancel, onCreated }: FormProps) {
  const [draft, setDraft] = useState<ProjectDraft>(() => initialProjectDraft(defaultLocation));
  const [step, setStep] = useState(0);
  const [reviewing, setReviewing] = useState(false);
  const [clientDialog, setClientDialog] = useState(false);
  const [stepError, setStepError] = useState("");
  const clientButtonRef = useRef<HTMLButtonElement>(null);
  const templates = useQuery({
    queryKey: ["project-templates", draft.projectTypeId],
    queryFn: () => api.get<ProjectTemplate[]>(`/project-templates?project_type_id=${draft.projectTypeId}`),
    enabled: Boolean(draft.projectTypeId),
  });
  const create = useMutation({
    mutationFn: () => api.post<ProjectOnboardingResult>("/projects/onboard", onboardingPayload(draft)),
    onSuccess: (result) => {
      if (draft.location) rememberLocation(draft.location);
      onCreated(result);
    },
  });

  function update(changes: Partial<ProjectDraft>) {
    setDraft((current) => ({ ...current, ...changes }));
    setStepError("");
  }

  function validateCurrentStep(): string | null {
    if (step === 0) {
      if (!draft.name.trim()) return "Escribe el nombre del proyecto.";
      if (!draft.responsibleName.trim()) return "Escribe el arquitecto o responsable.";
      if (!draft.clientId && !draft.newClient) return "Selecciona un cliente o crea uno nuevo.";
    }
    if (step === 1 && !draft.location) return "Selecciona una ubicación del catálogo.";
    if (step === 2) {
      if (!draft.projectTypeId) return "Selecciona el tipo de proyecto.";
      if (draft.approxArea) {
        try { normalizeDecimal(draft.approxArea); } catch (error) { return (error as Error).message; }
      }
      if (draft.floorCount && !/^[1-9]\d*$/.test(draft.floorCount)) {
        return "El número de plantas debe ser un entero positivo.";
      }
      if (draft.floorCount && BigInt(draft.floorCount) > 2_147_483_647n) {
        return "El número de plantas es demasiado grande.";
      }
    }
    return null;
  }

  function continueStep(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const error = validateCurrentStep();
    if (error) {
      setStepError(error);
      return;
    }
    if (step === STEPS.length - 1) setReviewing(true);
    else setStep((current) => current + 1);
  }

  function useNewClient(client: ClientCreate) {
    update({ newClient: client, clientId: "" });
    setClientDialog(false);
    requestAnimationFrame(() => clientButtonRef.current?.focus());
  }

  const selectedClient = draft.newClient?.name
    ?? clients.find((client) => client.id === draft.clientId)?.name
    ?? "Sin seleccionar";
  const selectedType = projectTypes.find((item) => item.id === draft.projectTypeId);
  const selectedTemplate = templates.data?.find((item) => item.id === draft.templateId);

  return <section className="project-wizard" aria-labelledby="project-wizard-title">
    <header className="wizard-header">
      <div>
        <span>Nueva obra</span>
        <h2 id="project-wizard-title">Ficha de arranque</h2>
        <p>Completa solo lo necesario. Podrás editar el detalle después.</p>
      </div>
      <button className="text-button" type="button" onClick={onCancel}>Cerrar</button>
    </header>
    <ol className="wizard-steps" aria-label="Progreso del proyecto">
      {STEPS.map((label, index) => <li key={label} className={index === step && !reviewing ? "active" : index < step || reviewing ? "complete" : ""} aria-current={index === step && !reviewing ? "step" : undefined}>
        <span>{String(index + 1).padStart(2, "0")}</span>{label}
      </li>)}
    </ol>

    {reviewing ? <div className="wizard-review">
      <div className="panel-title"><span>Comprobación final</span><h2>Revisa antes de crear</h2></div>
      <dl>
        <div><dt>Proyecto</dt><dd>{draft.name}</dd></div>
        <div><dt>Responsable</dt><dd>{draft.responsibleName}</dd></div>
        <div><dt>Cliente</dt><dd>{selectedClient}</dd></div>
        <div><dt>Ubicación</dt><dd>{draft.location?.label}</dd></div>
        <div><dt>Tipo</dt><dd>{selectedType?.name}</dd></div>
        <div><dt>Inicio</dt><dd>{draft.tentativeStartDate || "Por definir"}</dd></div>
        <div className="span-2"><dt>Presupuesto inicial</dt><dd>{selectedTemplate?.name ?? "Sin plantilla"}</dd></div>
      </dl>
      <Feedback error={create.error} />
      {create.error ? <button className="text-button" type="button" onClick={() => { setReviewing(false); setStep(0); create.reset(); }}>Volver a datos del proyecto</button> : null}
      <div className="form-actions">
        <button className="button ghost" type="button" onClick={() => setReviewing(false)}>Volver</button>
        <button className="button primary" type="button" disabled={create.isPending} onClick={() => create.mutate()}>{create.isPending ? "Creando proyecto…" : "Crear proyecto"}</button>
      </div>
    </div> : <form className="wizard-form" onSubmit={continueStep}>
      {step === 0 ? <div className="wizard-fields">
        <div className="panel-title"><span>Paso 01</span><h2>Proyecto y cliente</h2></div>
        <label>Nombre del proyecto
          <input autoFocus required value={draft.name} onChange={(event) => update({ name: event.target.value })} placeholder="Casa Paccha" />
        </label>
        <label>Arquitecto o responsable
          <input required value={draft.responsibleName} onChange={(event) => update({ responsibleName: event.target.value })} placeholder="Arq. Jostin" />
        </label>
        <label>Cliente existente
          <select value={draft.clientId} onChange={(event) => update({ clientId: event.target.value, newClient: null })}>
            <option value="">Selecciona un cliente</option>
            {clients.map((client) => <option key={client.id} value={client.id}>{client.name}</option>)}
          </select>
        </label>
        <div className="client-create-choice">
          <span>o registra uno sin salir</span>
          <button ref={clientButtonRef} className="button ghost" type="button" onClick={() => setClientDialog(true)}>Crear cliente</button>
          {draft.newClient ? <strong>{draft.newClient.name}</strong> : null}
        </div>
        <label className="span-2">Descripción <span className="optional-label">Opcional</span>
          <textarea rows={2} value={draft.description} onChange={(event) => update({ description: event.target.value })} />
        </label>
      </div> : null}

      {step === 1 ? <div className="wizard-fields">
        <div className="panel-title"><span>Paso 02</span><h2>Ubicación de la obra</h2></div>
        <LocationSearch key={draft.location?.id ?? "location-empty"} value={draft.location} onChange={(location) => update({ location })} />
        <label className="span-2">Dirección o referencia <span className="optional-label">Opcional</span>
          <textarea rows={2} value={draft.address} onChange={(event) => update({ address: event.target.value })} placeholder="Calle, sector o referencia para llegar" />
        </label>
      </div> : null}

      {step === 2 ? <div className="wizard-fields">
        <div className="panel-title"><span>Paso 03</span><h2>Características principales</h2></div>
        <label>Tipo de proyecto
          <select required value={draft.projectTypeId} onChange={(event) => update({ projectTypeId: event.target.value, templateId: null })}>
            <option value="">Selecciona un tipo</option>
            {projectTypes.map((type) => <option key={type.id} value={type.id}>{type.name}</option>)}
          </select>
        </label>
        <label>Área aproximada <span className="optional-label">m² · Opcional</span>
          <input aria-label="Área aproximada" inputMode="decimal" value={draft.approxArea} onChange={(event) => update({ approxArea: event.target.value })} placeholder="120" />
        </label>
        <label>Número de plantas <span className="optional-label">Opcional</span>
          <input aria-label="Número de plantas" inputMode="numeric" value={draft.floorCount} onChange={(event) => update({ floorCount: event.target.value })} placeholder="1" />
        </label>
        <label>Inicio tentativo <span className="optional-label">Opcional</span>
          <input type="date" value={draft.tentativeStartDate} onChange={(event) => update({ tentativeStartDate: event.target.value })} />
        </label>
        <label>Fecha base de precios
          <input type="date" required value={draft.baseDate} onChange={(event) => update({ baseDate: event.target.value })} />
        </label>
      </div> : null}

      {step === 3 ? <div className="wizard-fields template-step">
        <div className="panel-title"><span>Paso 04</span><h2>Estructura inicial</h2></div>
        {templates.isLoading ? <LoadingBlock /> : <TemplatePicker templates={templates.data ?? []} value={draft.templateId} onChange={(templateId) => update({ templateId })} />}
      </div> : null}

      {stepError ? <div className="feedback error" role="alert">{stepError}</div> : null}
      <div className="wizard-actions">
        <button className="button ghost" type="button" onClick={() => step === 0 ? onCancel() : setStep((current) => current - 1)}>{step === 0 ? "Cancelar" : "Volver"}</button>
        <button className="button primary">{step === STEPS.length - 1 ? "Revisar proyecto" : "Continuar"}</button>
      </div>
    </form>}
    {clientDialog ? <ClientQuickCreate onUse={useNewClient} onCancel={() => { setClientDialog(false); requestAnimationFrame(() => clientButtonRef.current?.focus()); }} /> : null}
  </section>;
}

export function ProjectWizard(props: Props) {
  const defaultLocation = useQuery({
    queryKey: ["locations", "default"],
    queryFn: () => api.get<LocationSearchResult>("/locations/default"),
  });
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get<Client[]>("/clients") });
  const projectTypes = useQuery({ queryKey: ["project-types"], queryFn: () => api.get<ProjectType[]>("/project-types") });
  if (defaultLocation.isLoading || clients.isLoading || projectTypes.isLoading) return <div className="editor-panel"><LoadingBlock /></div>;
  if (defaultLocation.error || clients.error || projectTypes.error || !defaultLocation.data) {
    return <div className="editor-panel"><Feedback error={defaultLocation.error ?? clients.error ?? projectTypes.error ?? new Error("No se pudo cargar el catálogo inicial.")} /></div>;
  }
  const preferredLocation = getRememberedLocation() ?? defaultLocation.data;
  return <ProjectWizardForm
    {...props}
    clients={clients.data ?? []}
    projectTypes={projectTypes.data ?? []}
    defaultLocation={preferredLocation}
  />;
}
