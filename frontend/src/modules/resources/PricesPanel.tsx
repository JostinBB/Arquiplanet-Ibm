import { useState, type FormEvent } from "react";

import { api } from "../../shared/api";
import { parseUsdCents, todayIso } from "../../shared/format";
import { Feedback } from "../../shared/components/Feedback";

export function PriceForm({ resourceId, onSaved }: { resourceId: string; onSaved: () => void }) {
  const [error, setError] = useState<unknown>();
  const [pending, setPending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(undefined); setPending(true);
    const form = event.currentTarget;
    const data = new FormData(form);
    try {
      await api.post(`/resources/${resourceId}/prices`, {
        amount_cents: parseUsdCents(String(data.get("price"))), source: data.get("source"),
        supplier: data.get("supplier") || null, country: "Ecuador", province: "Azuay", canton: "Cuenca",
        captured_at: data.get("captured_at"), valid_from: data.get("valid_from"), valid_to: null,
        tax_included: false, tax_rate: "0.130000",
      });
      form.reset(); onSaved();
    } catch (caught) { setError(caught); } finally { setPending(false); }
  }

  return <form className="inline-form price-form" onSubmit={submit}>
    <label>Precio USD<input name="price" inputMode="decimal" placeholder="10,25" required /></label>
    <label>Fuente<input name="source" placeholder="Cotización local" required /></label>
    <label>Proveedor<input name="supplier" placeholder="Opcional" /></label>
    <label>Capturado<input name="captured_at" type="date" defaultValue={todayIso()} required /></label>
    <label>Válido desde<input name="valid_from" type="date" defaultValue={todayIso()} required /></label>
    <Feedback error={error} />
    <button className="button primary" disabled={pending}>Guardar precio</button>
  </form>;
}
