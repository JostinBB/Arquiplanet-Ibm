export function parseUsdCents(raw: string): number {
  const compact = raw.trim().replace(/\s/g, "");
  const normalized = compact.includes(",")
    ? compact.replace(/\./g, "").replace(",", ".")
    : compact;
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) {
    throw new Error("Ingresa un valor monetario válido");
  }
  const [whole, fraction = ""] = normalized.split(".");
  const cents = BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
  if (cents > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error("El valor es demasiado grande");
  return Number(cents);
}

export function parseIntegerCents(raw: string): number {
  const compact = raw.trim().replace(/\s/g, "");
  if (!/^\d+$/.test(compact)) {
    throw new Error("Ingresa un valor entero de centavos válido");
  }
  const cents = BigInt(compact);
  if (cents > BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new Error("El valor en centavos es demasiado grande");
  }
  return Number(cents);
}

export function normalizeDecimal(raw: string): string {
  const normalized = raw.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,6})?$/.test(normalized)) {
    throw new Error("Ingresa un valor con hasta 6 decimales");
  }
  return normalized;
}

export function formatUsd(cents: number): string {
  const negative = cents < 0;
  const absolute = BigInt(Math.abs(cents));
  const whole = absolute / 100n;
  const fraction = String(absolute % 100n).padStart(2, "0");
  const grouped = new Intl.NumberFormat("es-EC", { maximumFractionDigits: 0 }).format(Number(whole));
  return `${negative ? "-" : ""}$${grouped},${fraction}`;
}

export function formatDecimal(value: string | number | null | undefined): string {
  return formatDecimalString(value === null || value === undefined ? value : String(value), {
    minimumFractionDigits: 3,
    maximumFractionDigits: 6,
  });
}

export function normalizePercentage(raw: string): string {
  const normalized = normalizeDecimal(raw);
  const [wholeRaw, fraction = ""] = normalized.split(".");
  if (fraction.length > 2) throw new Error("El porcentaje admite máximo 2 decimales");
  const whole = wholeRaw.replace(/^0+(?=\d)/, "");
  if (whole.length > 3 || (whole.length === 3 && whole > "100") || (whole === "100" && /[1-9]/.test(fraction))) {
    throw new Error("El porcentaje debe estar entre 0 y 100");
  }
  return normalized;
}

interface DecimalFormatOptions {
  minimumFractionDigits?: number;
  maximumFractionDigits?: number;
}

/** Formats an API decimal string without passing through IEEE-754 numbers. */
export function formatDecimalString(
  value: string | null | undefined,
  options: DecimalFormatOptions = {},
): string {
  if (value === null || value === undefined) return "—";
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!match) return value;

  const minimum = Math.max(0, Math.min(6, options.minimumFractionDigits ?? 0));
  const maximum = Math.max(minimum, Math.min(6, options.maximumFractionDigits ?? 6));
  const sign = match[1];
  const integer = match[2].replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  let fraction = (match[3] ?? "").slice(0, maximum);
  while (fraction.length > minimum && fraction.endsWith("0")) fraction = fraction.slice(0, -1);
  fraction = fraction.padEnd(minimum, "0");
  return `${sign}${integer}${fraction ? `,${fraction}` : ""}`;
}

export function todayIso(date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
