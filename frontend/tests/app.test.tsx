import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "../src/app/App";

describe("mesa técnica", () => {
  it("muestra la navegación técnica aprobada", () => {
    render(<App />);

    for (const label of ["Proyectos", "Recursos", "Precios", "APUs", "Presupuestos", "Cronograma", "Ejecución", "Almacén", "Analítica", "Historial"]) {
      expect(screen.getByRole("link", { name: new RegExp(`${label}$`) })).toBeInTheDocument();
    }
  });
});
