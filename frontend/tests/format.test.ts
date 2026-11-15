import { describe, expect, it } from "vitest";

import * as formatters from "../src/shared/format";
import { formatDecimal, formatDecimalString, normalizePercentage } from "../src/shared/format";

const parseIntegerCents = (
  formatters as typeof formatters & { parseIntegerCents(raw: string): number }
).parseIntegerCents;

describe("formatDecimalString", () => {
  it("formatea decimales sin perder precisión al convertirlos a número", () => {
    expect(formatDecimalString("75.00", { minimumFractionDigits: 2 })).toBe("75,00");
    expect(formatDecimalString("123456789012345678.500000")).toBe("123.456.789.012.345.678,5");
    expect(formatDecimalString("0.000001")).toBe("0,000001");
  });

  it("mantiene exactos los decimales usados por APUs y presupuestos", () => {
    expect(formatDecimal("123456789012345678.500000")).toBe("123.456.789.012.345.678,500");
  });

  it("valida porcentajes como cadenas decimales", () => {
    expect(normalizePercentage("45,83")).toBe("45.83");
    expect(() => normalizePercentage("10.123")).toThrow("máximo 2 decimales");
    expect(() => normalizePercentage("100.01")).toThrow("entre 0 y 100");
  });
});

describe("parseIntegerCents", () => {
  it("convierte texto entero sin perder centavos fuera del rango seguro", () => {
    expect(() => parseIntegerCents("9007199254740992")).toThrow("demasiado grande");
    expect(parseIntegerCents("9007199254740991")).toBe(Number.MAX_SAFE_INTEGER);
  });
});
