import type { ReactNode } from "react";

export function PageHeader({ index, title, description, actions }: { index: string; title: string; description: string; actions?: ReactNode }) {
  return (
    <header className="page-heading">
      <div><p className="eyebrow">Plano {index} / banco técnico</p><h1>{title}</h1><p>{description}</p></div>
      {actions ? <div className="heading-actions">{actions}</div> : null}
    </header>
  );
}
