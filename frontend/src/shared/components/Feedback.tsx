export function Feedback({ error, success }: { error?: unknown; success?: string }) {
  if (error instanceof Error) return <div className="feedback error" role="alert">{error.message}</div>;
  if (success) return <div className="feedback success" role="status">{success}</div>;
  return null;
}

export function LoadingBlock() { return <div className="loading-block">Leyendo registros…</div>; }
export function EmptyRows({ children }: { children: string }) { return <div className="empty-rows">{children}</div>; }
