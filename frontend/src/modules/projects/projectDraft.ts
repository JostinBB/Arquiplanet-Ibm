import { normalizeDecimal, todayIso } from "../../shared/format";
import type { ClientCreate, LocationSearchResult } from "../../shared/types";


export type ProjectDraft = {
  name: string;
  description: string;
  clientId: string;
  newClient: ClientCreate | null;
  responsibleName: string;
  location: LocationSearchResult | null;
  address: string;
  projectTypeId: string;
  approxArea: string;
  floorCount: string;
  tentativeStartDate: string;
  baseDate: string;
  templateId: string | null;
};

export const initialProjectDraft = (
  defaultLocation: LocationSearchResult | null,
): ProjectDraft => ({
  name: "",
  description: "",
  clientId: "",
  newClient: null,
  responsibleName: "",
  location: defaultLocation,
  address: "",
  projectTypeId: "",
  approxArea: "",
  floorCount: "",
  tentativeStartDate: "",
  baseDate: todayIso(),
  templateId: null,
});

export function onboardingPayload(draft: ProjectDraft) {
  return {
    name: draft.name.trim(),
    description: draft.description.trim() || null,
    client_id: draft.newClient ? null : draft.clientId,
    new_client: draft.newClient,
    responsible_name: draft.responsibleName.trim(),
    project_type_id: draft.projectTypeId,
    parish_id: draft.location?.id ?? "",
    address: draft.address.trim() || null,
    approx_area: draft.approxArea ? normalizeDecimal(draft.approxArea) : null,
    floor_count: draft.floorCount ? parseInt(draft.floorCount, 10) : null,
    tentative_start_date: draft.tentativeStartDate || null,
    base_date: draft.baseDate,
    template_id: draft.templateId,
  };
}
