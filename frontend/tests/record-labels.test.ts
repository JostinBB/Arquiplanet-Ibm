import { afterEach, describe, expect, it } from "vitest";

import { humanRecordLabel } from "../src/shared/recordLabels";
import { getPreferredCantonId, rememberCantonId } from "../src/modules/projects/lastLocation";


describe("etiquetas humanas", () => {
  afterEach(() => window.localStorage.clear());

  it("muestra números legibles sin exponer el código interno", () => {
    expect(humanRecordLabel("Proyecto", 1)).toBe("Proyecto 01");
    expect(humanRecordLabel("APU", 12)).toBe("APU 12");
    expect(humanRecordLabel("Presupuesto", 123)).toBe("Presupuesto 123");
  });

  it("recuerda un cantón válido y usa Cuenca cuando no existe una preferencia", () => {
    const cantons = [
      { id: "cuenca", province_id: "azuay", name: "Cuenca" },
      { id: "gualaceo", province_id: "azuay", name: "Gualaceo" },
    ];

    expect(getPreferredCantonId(cantons)).toBe("cuenca");
    rememberCantonId("gualaceo");
    expect(getPreferredCantonId(cantons)).toBe("gualaceo");
    rememberCantonId("removed-canton");
    expect(getPreferredCantonId(cantons)).toBe("cuenca");
  });
});
