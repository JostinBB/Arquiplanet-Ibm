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
  if (value === null || value === undefined) return "—";
  return new Intl.NumberFormat("es-EC", { minimumFractionDigits: 3, maximumFractionDigits: 6 }).format(
    Number(value),
  );
}

export function todayIso(date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
