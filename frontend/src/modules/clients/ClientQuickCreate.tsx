import { useState, type FormEvent } from "react";

import type { ClientCreate } from "../../shared/types";


type Props = {
  onUse: (client: ClientCreate) => void;
  onCancel: () => void;
};

export function ClientQuickCreate({ onUse, onCancel }: Props) {
  const [form, setForm] = useState<ClientCreate>({ name: "", client_type: "person" });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onUse({
      ...form,
      name: form.name.trim(),
      identification: form.identification?.trim() || null,
      email: form.email?.trim() || null,
      phone: form.phone?.trim() || null,
    });
  }

  return <div className="dialog-backdrop">
    <section className="client-dialog" role="dialog" aria-modal="true" aria-labelledby="client-dialog-title">
      <form onSubmit={submit}>
        <div className="panel-title">
          <span>Registro reutilizable</span>
          <h2 id="client-dialog-title">Nuevo cliente</h2>
        </div>
        <label>Nombre del cliente
          <input autoFocus required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        </label>
        <label>Tipo de cliente
          <select value={form.client_type} onChange={(event) => setForm({ ...form, client_type: event.target.value as ClientCreate["client_type"] })}>
            <option value="person">Persona</option>
            <option value="company">Empresa</option>
          </select>
        </label>
        <label>Identificación <span className="optional-label">Opcional</span>
          <input value={form.identification ?? ""} onChange={(event) => setForm({ ...form, identification: event.target.value })} />
        </label>
        <label>Teléfono <span className="optional-label">Opcional</span>
          <input value={form.phone ?? ""} onChange={(event) => setForm({ ...form, phone: event.target.value })} />
        </label>
        <label className="span-2">Correo <span className="optional-label">Opcional</span>
          <input type="email" value={form.email ?? ""} onChange={(event) => setForm({ ...form, email: event.target.value })} />
        </label>
        <div className="form-actions span-2">
          <button className="button ghost" type="button" onClick={onCancel}>Cancelar</button>
          <button className="button primary">Usar este cliente</button>
        </div>
      </form>
    </section>
  </div>;
}
