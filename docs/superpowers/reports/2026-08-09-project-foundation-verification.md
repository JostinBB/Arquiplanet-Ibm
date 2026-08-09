# Verificación del incremento: fundamento profesional de proyectos

Fecha: 2026-08-09  
Rama: `codex/simple-ux-normalized-data`  
Especificación: `docs/superpowers/specs/2026-08-09-project-foundation-design.md`

La sección 14 de la especificación enumera 12 criterios de aceptación. Esta tabla enlaza cada criterio con evidencia concreta del estado entregado.

| # | Criterio | Evidencia | Resultado |
|---:|---|---|---|
| 1 | El proyecto existente abre sin pérdida | Playwright CLI abrió `Casa Bellavista` y recibió `GET /projects/{id}` y `GET /dashboard` con `200`; captura `output/playwright/project-foundation/dashboard-desktop.png`. | Cumple |
| 2 | `pac` encuentra Paccha y Paccha inicia el asistente | `backend/tests/test_locations.py`, `backend/tests/test_location_import.py`, `frontend/tests/projects.test.tsx` y `frontend/e2e/project-onboarding.spec.ts`; API real devolvió código `010160`. | Cumple |
| 3 | Se puede elegir una ubicación del catálogo nacional | Importador DPA validado con 25 provincias/zonas, 223 cantones y 1.318 parroquias/cabeceras; el E2E integral cambió Paccha por Gualaceo. | Cumple |
| 4 | Se puede crear o reutilizar cliente | `backend/tests/test_clients.py`, casos de onboarding con cliente nuevo y existente, y alta breve en `project-onboarding.spec.ts`. | Cumple |
| 5 | El proyecto guarda cliente, responsable, tipo, área, plantas y fecha | Contratos y persistencia en `backend/tests/test_project_onboarding.py`; el E2E confirmó área decimal `120.500000`, cliente y ubicación. | Cumple |
| 6 | Cuatro plantillas crean solo estructura editable | `backend/tests/test_project_templates.py` verifica cuatro plantillas, compatibilidad por tipo, capítulos vacíos y ausencia de precios, APU y partidas. | Cumple |
| 7 | Onboarding transaccional y auditable | `backend/tests/test_project_onboarding.py` induce un fallo y verifica rollback total; `backend/tests/test_architecture.py` exige un solo `commit` y `rollback`; eventos comparten `correlation_id`. | Cumple |
| 8 | Dashboard usa datos reales o `N/D` explicado | `backend/tests/test_project_dashboard.py` y `frontend/tests/project-dashboard.test.tsx`; CLI revisó presupuesto real y estado de línea base faltante. | Cumple |
| 9 | Lint, tipos, unitarias, integración y Playwright pasan | Backend: 310 pruebas. Frontend: 95 pruebas, TypeScript/Vite y ESLint. E2E de onboarding y flujo integral en Chromium. | Cumple |
| 10 | Escritorio, laptop, tablet y móvil revisados | Playwright CLI: 1440×1000, 1280×720, 768×1024, 390×844, 375×812 y paisaje 844×390; sin overflow, errores de consola ni controles visibles menores a 44 px. | Cumple |
| 11 | README refleja módulos, esquema, flujo y fuente territorial | README actualizado con arquitectura modular, ER, clases, casos de uso, secuencia atómica, DPA 2026, migración y recuperación. | Cumple |
| 12 | Sin precios oficiales ficticios, JSON monolítico ni dependencias innecesarias | Las plantillas solo contienen FK de clasificaciones; el dinero existente sigue en centavos; DPA se carga desde CSV versionado; módulos `clients`, `templates`, `locations` y `projects` conservan capas explícitas. | Cumple |

## Evidencia de despliegue local

- `docker compose ps`: PostgreSQL, FastAPI y Nginx saludables.
- `alembic current` y `alembic heads`: `0009 (head)`.
- API: `health=ok`, catálogo `DPA-2026`, Paccha `010160`, 5 tipos y 4 plantillas.
- Playwright CLI `0.1.18` instalado con Chromium y sesión aislada; `prefers-reduced-motion` reduce transiciones a `0.01 ms`.
- `git diff --check`: limpio.

## Alcance que continúa

Este incremento está cerrado, pero el objetivo global continúa activo. Quedan para ciclos posteriores el editor de presupuesto tipo hoja de cálculo, PDF profesional para clientes, calendario moderno con reprogramación/feriados y dos proyectos demostrativos completos.
