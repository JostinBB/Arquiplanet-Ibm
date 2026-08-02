export function humanRecordLabel(kind: string, displayNumber: number): string {
  return `${kind} ${String(displayNumber).padStart(2, "0")}`;
}
