import type { Canton, LocationSearchResult } from "../../shared/types";


const LAST_CANTON_KEY = "arquiplanet:last-canton-id";
const LAST_LOCATION_KEY = "arquiplanet:last-project-location";

export function rememberLocation(location: LocationSearchResult): void {
  window.localStorage.setItem(LAST_LOCATION_KEY, JSON.stringify(location));
  rememberCantonId(location.canton_id);
}

export function getRememberedLocation(): LocationSearchResult | null {
  const raw = window.localStorage.getItem(LAST_LOCATION_KEY);
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as LocationSearchResult;
    return value?.id && value?.label ? value : null;
  } catch {
    return null;
  }
}

export function rememberCantonId(cantonId: string): void {
  window.localStorage.setItem(LAST_CANTON_KEY, cantonId);
}

export function getPreferredCantonId(cantons: Canton[]): string {
  const remembered = window.localStorage.getItem(LAST_CANTON_KEY);
  if (remembered && cantons.some((canton) => canton.id === remembered)) return remembered;
  return cantons.find((canton) => canton.name === "Cuenca")?.id ?? cantons[0]?.id ?? "";
}
