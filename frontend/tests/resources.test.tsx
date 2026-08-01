import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { PriceForm } from "../src/modules/resources/PricesPanel";
import { api } from "../src/shared/api";
import { normalizeDecimal, parseUsdCents, todayIso } from "../src/shared/format";

describe("precios exactos", () => {
  it("convierte moneda ecuatoriana a centavos sin float", () => {
    expect(parseUsdCents("10,25")).toBe(1025);
    expect(parseUsdCents("1.250,07")).toBe(125007);
  });

  it("usa la fecha civil local aunque UTC ya sea el día siguiente", () => {
    expect(todayIso(new Date(2026, 6, 31, 23, 30))).toBe("2026-07-31");
  });

  it("normaliza cantidades tecnicas con coma sin usar aritmetica flotante", () => {
    expect(normalizeDecimal(" 1,250000 ")).toBe("1.250000");
    expect(normalizeDecimal("0.125")).toBe("0.125");
    expect(() => normalizeDecimal("1,2345678")).toThrow("hasta 6 decimales");
  });

  it("envía 1025 centavos para un precio visible de 10,25", async () => {
    const user = userEvent.setup();
    const post = vi.spyOn(api, "post").mockResolvedValue({ id: "price-1" });
    render(<PriceForm resourceId="resource-1" onSaved={() => undefined} />);

    await user.type(screen.getByLabelText("Precio USD"), "10,25");
    await user.type(screen.getByLabelText("Fuente"), "Ferretería Cuenca");
    await user.click(screen.getByRole("button", { name: "Guardar precio" }));

    expect(post).toHaveBeenCalledWith(
      "/resources/resource-1/prices",
      expect.objectContaining({ amount_cents: 1025, source: "Ferretería Cuenca" }),
    );
    post.mockRestore();
  });
});
