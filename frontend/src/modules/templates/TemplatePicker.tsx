import type { ProjectTemplate } from "../../shared/types";


type Props = {
  templates: ProjectTemplate[];
  value: string | null;
  onChange: (templateId: string | null) => void;
};

export function TemplatePicker({ templates, value, onChange }: Props) {
  return <fieldset className="template-picker">
    <legend>¿Cómo quieres empezar el presupuesto?</legend>
    <label className="template-option">
      <input aria-label="Sin plantilla" type="radio" name="template" checked={value === null} onChange={() => onChange(null)} />
      <span><strong>Sin plantilla</strong><small>Empieza vacío y agrega solo los rubros que necesites.</small></span>
    </label>
    {templates.map((template) => <label className="template-option" key={template.id}>
      <input aria-label={template.name} type="radio" name="template" checked={value === template.id} onChange={() => onChange(template.id)} />
      <span>
        <strong>{template.name}</strong>
        <small>{template.description} · {template.sections.length} rubros vacíos</small>
      </span>
    </label>)}
  </fieldset>;
}
