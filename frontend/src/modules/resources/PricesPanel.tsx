import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "../../shared/api";
import { parseUsdCents, todayIso } from "../../shared/format";
import type { Canton } from "../../shared/types";
import { Feedback } from "../../shared/components/Feedback";
import { getPreferredCantonId, rememberCantonId } from "../projects/lastLocation";

export function PriceForm({ resourceId, unitSymbol, onSaved }: { resourceId: string; unitSymbol?: string; onSaved: () => void }) {
  const [error, setError] = useState<unknown>();
  const [pending, setPending] = useState(false);
  const [price, setPrice] = useState("");
  const [cantonId, setCantonId] = useState("");
  const cantons = useQuery({
    queryKey: ["locations", "cantons", "Azuay"],
    queryFn: () => api.get<Canton[]>("/locations/cantons?province=Azuay"),
  });
  useEffect(() => {
    if (cantons.data?.length && !cantonId) {
      setCantonId(getPreferredCantonId(cantons.data));
    }
  }, [cantons.data, cantonId]);
  let centsPreview: number | null = null;
  try { centsPreview = price ? parseUsdCents(price) : null; } catch { centsPreview = null; }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(undefined); setPending(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await api.post(`/resources/${resourceId}/prices`, {
        amount_cents: parseUsdCents(String(data.get("price"))), source: data.get("source"),
        supplier: data.get("supplier") || null, canton_id: cantonId,
        captured_at: data.get("captured_at"), valid_from: data.get("valid_from"), valid_to: null,
        tax_included: false, tax_rate: "0.130000",
      });
      rememberCantonId(cantonId);
      form.reset(); setPrice(""); onSaved();
    } catch (caught) { setError(caught); } finally { setPending(false); }
  }

  return <form className="inline-form price-form" onSubmit={submit}>
    <label>Precio USD<input aria-label="Precio USD" name="price" inputMode="decimal" placeholder="10,25" value={price} onChange={(event) => setPrice(event.target.value)} required />{unitSymbol ? <small className="field-helper">El precio corresponde a 1 {unitSymbol}.</small> : null}{centsPreview !== null ? <small className="cents-preview">Se guardará como {centsPreview} centavos.</small> : null}</label>
    <label>Fuente<input name="source" placeholder="Cotización local" required /></label>
    <label>Proveedor<input name="supplier" placeholder="Opcional" /></label>
    <label>Ciudad o cantón<select aria-label="Ciudad o cantón" name="canton_id" value={cantonId} onChange={(event) => setCantonId(event.target.value)} required><option value="" disabled>{cantons.isLoading ? "Cargando…" : "Selecciona una ciudad"}</option>{cantons.data?.map((canton) => <option key={canton.id} value={canton.id}>{canton.name}</option>)}</select><small className="field-helper">Provincia del Azuay, Ecuador.</small></label>
    <label>Capturado<input name="captured_at" type="date" defaultValue={todayIso()} required /></label>
    <label>Válido desde<input name="valid_from" type="date" defaultValue={todayIso()} required /></label>
    <Feedback error={error} />
    <button className="button primary" disabled={pending || !cantonId}>Guardar precio</button>
  </form>;
}
