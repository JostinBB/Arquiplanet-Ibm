export function DocumentsEmptyState({
  onUpload,
  onCreateFolder,
  readOnly = false,
}: {
  onUpload: () => void;
  onCreateFolder: () => void;
  readOnly?: boolean;
}) {
  return (
    <section className="documents-empty" aria-labelledby="documents-empty-title">
      <p className="documents-coordinate" aria-hidden="true">0 archivos / raíz</p>
      <h2 id="documents-empty-title">Aún no hay archivos aquí</h2>
      <p>Sube planos, modelos, informes o contratos, o crea una carpeta para ordenar la obra.</p>
      {readOnly ? <p className="documents-empty-readonly">Puedes consultar o descargar archivos existentes.</p> : (
        <div className="documents-empty-actions">
          <button className="button primary" type="button" onClick={onUpload}>Subir archivos</button>
          <button className="button ghost" type="button" onClick={onCreateFolder}>Crear carpeta</button>
        </div>
      )}
    </section>
  );
}
