import type { Canton } from "../../shared/types";


const LAST_CANTON_KEY = "arquiplanet:last-canton-id";

export function rememberCantonId(cantonId: string): void {
  window.localStorage.setItem(LAST_CANTON_KEY, cantonId);
}

export function getPreferredCantonId(cantons: Canton[]): string {
  const remembered = window.localStorage.getItem(LAST_CANTON_KEY);
  if (remembered && cantons.some((canton) => canton.id === remembered)) return remembered;
  return cantons.find((canton) => canton.name === "Cuenca")?.id ?? cantons[0]?.id ?? "";
}
