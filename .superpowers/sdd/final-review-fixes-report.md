# Final review fixes report

Date: 2026-08-01
Branch: `codex/apu-library-pricing`
Base commit: `039a3be`

## Outcome

All seven final-review findings were implemented. The complete backend, frontend, rebuilt-Docker, Playwright, migration, and real-workbook verification gates pass. Docker volumes were preserved.

## Focused RED/GREEN evidence

### 1. Budget item domain eligibility

- RED: `python -m pytest tests/test_budgets.py::test_budget_rejects_project_apu_from_a_different_project -q ...` failed because the API returned `201`, not `422`.
- GREEN: the same test passed after rejecting a project-scoped APU whose `project_id` differs from the budget project.
- RED: `python -m pytest tests/test_budgets.py::test_budget_rejects_apu_with_a_different_official_classification -q ...` failed because the API returned `201`, not `422`.
- GREEN: both new rejections, the existing unpublished-version rejection, and the existing eligible general-APU case passed (`4 passed`).

### 2. Safe Excel text and calculation descriptions

- RED (APU export): the malicious name was stored as `=HYPERLINK(...)`, not as apostrophe-prefixed text.
- GREEN: the malicious APU export test passed after adding shared `app.core.excel` serialization and applying it to all exported external/user strings.
- RED (budget export): `Resumen!B3` began with `=PROJECT`, not `'=PROJECT`.
- GREEN: the two malicious exporter tests passed together and assert no formula cells from the supplied values.
- RED (calculation wording): equipment exported the generic `Cantidad entrada ...` description.
- GREEN: equipment/labor now describe `cantidad de entrada × rendimiento` as the effective coefficient before waste and price; material/transport describe input quantity before waste and price. Both export files passed (`6 passed`).

### 3. Duplicate aggregate status

- RED: after duplicating a published version, the parent APU detail still reported `published` instead of `draft`.
- GREEN: duplicate/filter/audit regression plus existing publish/duplicate regressions passed (`3 passed`). The parent status transition is audited with before/after status snapshots; publishing continues to restore `published`.

### 4. Existing-volume migration and seed repair

- RED: a database built at Alembic `0001` and upgraded to head left the known `APU-001` classification null.
- GREEN: migration `0004` passed the `0001 → head → 0003` regression, backfilled only the joined `PRJ-001`/`PRES-001`/legacy section `01`/`APU-001` graph, preserved IDs/codes/version prices/totals, created `ix_apus_project_id` and `ix_apus_source_apu_id`, and dropped only those indexes on downgrade.
- RED: rerunning `seed_demo()` against the known legacy null graph left both classifications null.
- GREEN: the narrowly code-scoped demo repair and migration/seed suite passed (`5 passed`).

### 5–6. Import reconciliation and portable coverage

- A generated portable workbook contains cached formula XML, nine official sections, 85 item rows, one detailed APU, and price-only items.
- RED: three focused cases incorrectly remained in `ParsedReferenceBudget.apus`: APU name `#REF!`, component/direct variance `+3` cents, and complete-price variance `+3` cents.
- GREEN: all three cases are excluded from detailed APUs, produce explicit warning diagnostics, and import an internally consistent one-component fallback named from the budget item. `ExternalReference.details` retains source row/name/direct/component/indirect/complete-price values, reason codes, and both variances.
- Focused portable and rejection coverage passed (`4 passed`); the complete importer file passed (`6 passed`).
- Real workbook result: 35 accepted detailed APUs, 8 unavailable detailed APUs at rows `119, 148, 447, 606, 639, 1057, 1090, 1259`; nine sections, 85 items, idempotent import, and normalized total `10,490,040` cents.

### 7. Deterministic E2E and hygiene

- The mobile APU test no longer assumes seeded data is numerous enough to overflow. It asserts computed `max-height: 55vh`, `overflow-y: auto`, `overscroll-behavior: contain`, and horizontal `.table-scroll` containment.
- The blank line at EOF was removed from `backend/app/imports/__init__.py`.
- Full Vitest initially exposed a file-parallelism timeout while the same file passed quickly alone. Serial-file execution confirmed the root cause; `fileParallelism: false` makes the required exact command deterministic. The exact full command then passed all 24 tests.

## Final verification

- `python -m pytest -v --cov=app`: `93 passed in 16.07s`, total coverage `93%`.
- `npm test -- --run`: `6 passed` files, `24 passed` tests.
- `npm run lint`: exit `0`.
- `npm run build`: exit `0`, 112 modules transformed.
- `docker compose up -d --build`: exit `0`; images rebuilt without deleting volumes.
- `docker compose up -d --wait`: database, backend, and frontend healthy.
- `docker compose ps`: all three services `(healthy)`.
- `docker compose exec -T backend alembic current`: `0004 (head)`.
- `npm run e2e`: `4 passed` against the rebuilt stack.
- Real workbook in rebuilt backend: first and second import returned the same budget ID and total `10,490,040`; second-run table counts were unchanged (`second_run_stable: true`). Counts after each run: budgets 14, sections 28, items 178, APUs 154, versions 157, components 777, resources 380, prices 434, external references 550.
- `git diff --check`: clean.

## Files changed

- Domain/services: `backend/app/budgets/service.py`, `backend/app/apus/service.py`, `backend/app/core/seed.py`.
- Excel export: `backend/app/core/excel.py`, `backend/app/apus/export.py`, `backend/app/budgets/export.py`.
- Importer: `backend/app/imports/reference_budget.py`, `backend/app/imports/__init__.py`.
- Migration: `backend/migrations/versions/0004_repair_demo_classification_and_apu_indexes.py`.
- Backend regression coverage: `backend/tests/test_budgets.py`, `test_apu_library.py`, `test_apu_export.py`, `test_export.py`, `test_migrations.py`, `test_reference_import.py`, `test_schema.py`, `test_seed.py`.
- Frontend verification: `frontend/e2e/cost-flow.spec.ts`, `frontend/vite.config.ts`.

## Self-review and concerns

- Rechecked every binding finding against the diff; no uncovered requirement or unresolved critical/important issue was found.
- The real workbook remains an optional integration input when unavailable, while the generated portable fixture always exercises the core importer path.
- The preserved Docker volume already contained the same real-workbook import key, so counts before and after the first verification call were also equal. The required second-call idempotency, stable counts, stable budget ID, and invariant total were still directly verified.
- Two pre-existing permission-denied pytest temp directories can cause harmless Git status warnings; they were not modified or removed.
