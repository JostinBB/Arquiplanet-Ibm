import type { ResourceCategory, WorkClassification } from "./types";

export const workClassifications = [
  { value: "preliminares", label: "OBRAS PRELIMINARES", code: "PRE" },
  { value: "drenes_subdrenes", label: "DRENES Y SUBDRENES", code: "DRE" },
  { value: "hidrosanitarias", label: "OBRAS HIDROSANITARIAS", code: "HID" },
  { value: "cimentacion", label: "CIMENTACIÓN", code: "CIM" },
  { value: "estructura_metalica", label: "ESTRUCTURA METÁLICA", code: "MET" },
  { value: "mamposteria", label: "MAMPOSTERÍA", code: "MAM" },
  { value: "acabados", label: "ACABADOS", code: "ACA" },
  { value: "electrico", label: "SISTEMA ELÉCTRICO", code: "ELE" },
  { value: "exteriores", label: "EXTERIORES", code: "EXT" },
] as const satisfies readonly {
  value: WorkClassification;
  label: string;
  code: string;
}[];

export const resourceCategories = [
  { value: "material", label: "Material" },
  { value: "labor", label: "Mano de obra" },
  { value: "equipment", label: "Equipo" },
  { value: "transport", label: "Transporte" },
  { value: "auxiliary", label: "Auxiliar" },
] as const satisfies readonly { value: ResourceCategory; label: string }[];
