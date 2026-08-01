# Arquiplanet Costos

Primera demo local para proyectos de arquitectura y construcción en Cuenca, Ecuador. Permite registrar bancos de recursos y precios, crear APUs versionados, elaborar presupuestos auditables y exportarlos a Excel.

## Principios de cálculo

- Todo dinero se almacena como entero `BIGINT` en centavos USD.
- Cantidades, coeficientes, desperdicios, rendimientos y tasas usan `NUMERIC(18,6)`.
- Nunca se usa `float` para valores oficiales.
- Cada línea se redondea con `ROUND_HALF_UP` y los totales suman líneas ya redondeadas.
- Los APUs y presupuestos publicados son inmutables; los cambios crean una nueva versión o revisión.
- Las mutaciones, publicaciones, recálculos y exportaciones quedan en el historial con `local-admin`.

## Arranque con Docker

Requisitos: Docker Desktop con Compose v2 y puertos 5173/8000 disponibles.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Abrir:

- Aplicación: <http://localhost:5173>
- Documentación API: <http://localhost:8000/docs>
- Salud API: <http://localhost:8000/health>

Con `SEED_DEMO=true` se crea una sola vez el caso `Casa Bellavista`: dos unidades, un recurso con precio de Cuenca, un APU publicado y un presupuesto publicado. El sembrado es idempotente y no duplica registros al reiniciar.

### Importar el presupuesto Excel de referencia

El importador lee el libro en modo fórmula y en modo de valores cacheados, conserva el archivo fuente sin cambios y reconcilia las 85 partidas, las nueve secciones oficiales, el subtotal y el ajuste del 15 % antes de escribir en la base. Las partidas sin un APU detallado se enlazan a un APU general auxiliar, publicado y marcado como referencia solo-precio. Repetir el comando con el mismo nombre de archivo, fecha fuente y proyecto devuelve el presupuesto ya importado.

El libro original contiene precios unitarios con fracciones menores a un centavo. Como Arquiplanet almacena todo importe monetario en centavos enteros, cada subtotal persistido se recalcula con el precio unitario redondeado y la cantidad técnica de seis decimales. El valor original, el valor normalizado y su diferencia quedan registrados por partida en `external_references`, de modo que los recálculos futuros sean estables y la conversión nunca sea silenciosa.

Con la base migrada, ejecute desde `backend`:

```powershell
python -m app.imports.reference_budget "C:\ruta\PRESUPUESTO.xlsx" "UUID-DEL-PROYECTO"
```

También puede integrarlo al sembrado local:

```powershell
$env:SEED_DEMO = "true"
$env:REFERENCE_BUDGET_XLSX = "C:\ruta\PRESUPUESTO.xlsx"
python -m app.core.seed
```

Los errores de fórmula o diferencias mayores a un centavo detienen la importación e indican la celda fuente. La fila del libro que no contiene cantidad se conserva con cantidad cero y deja un diagnóstico en la referencia externa del presupuesto.

Para detener sin borrar datos:

```powershell
docker compose down
```

Para borrar también la base local (operación destructiva):

```powershell
docker compose down --volumes
```

## Desarrollo sin contenedores

Backend (Python 3.12–3.14 y PostgreSQL disponible):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend (Node 22 o superior):

```powershell
cd frontend
npm ci
npm run dev
```

## Verificación

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app

cd ..\frontend
npm test -- --run
npm run build
npm run e2e
```

## Migraciones y respaldo

Crear una migración después de cambiar modelos:

```powershell
cd backend
alembic revision --autogenerate -m "descripcion"
alembic upgrade head
```

Respaldar la base del volumen:

```powershell
docker compose exec -T db pg_dump -U arquiplanet arquiplanet > arquiplanet-backup.sql
```

Restaurar en una base vacía:

```powershell
Get-Content arquiplanet-backup.sql | docker compose exec -T db psql -U arquiplanet arquiplanet
```

## Alcance de esta primera versión

Incluye proyectos, unidades, recursos, historial de precios, APUs, versiones, componentes, presupuestos, rubros, partidas, ajustes, resumen de costos, auditoría y Excel de cinco hojas. El modelo está preparado para referencias BIM, clasificaciones y mediciones, pero la importación directa IFC/Revit, usuarios remotos, cotizaciones automáticas y trabajo multiempresa quedan fuera de esta demo.
