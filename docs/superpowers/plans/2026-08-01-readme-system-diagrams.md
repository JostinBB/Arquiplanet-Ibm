# README System Diagrams Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add accurate, readable Mermaid diagrams to `README.md` that explain the database, domain classes, use cases, and main execution sequences of Arquiplanet Costos.

**Architecture:** The README remains the single public entry point. Diagrams are generated from the current SQLAlchemy models and public services, with the core cost graph separated conceptually from polymorphic traceability tables. Mermaid keeps every diagram text-based and renderable by GitHub.

**Tech Stack:** Markdown, Mermaid, SQLAlchemy model definitions, FastAPI service contracts, PostgreSQL types.

## Global Constraints

- Every documented entity and relationship must exist in the current code.
- Money is `BIGINT` integer USD cents; technical values are `NUMERIC(18,6)` and never `float`.
- Published APU versions and budgets are immutable.
- The imported source workbook may contain sub-cent prices; source, normalized value, and variance stay traceable.
- Do not add image binaries or a Mermaid runtime dependency to the application.

---

### Task 1: Add the four documentation views

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: models from `backend/app/{projects,resources,apus,budgets,core}/models.py` and public workflows from their service/router modules.
- Produces: README sections `Cómo funciona`, `Esquema de base de datos`, `Diagrama de clases`, `Casos de uso`, and `Diagramas de secuencia`.

- [ ] **Step 1: Record the expected diagram inventory before editing**

Run:

```powershell
$readme = Get-Content README.md -Raw
@('erDiagram', 'classDiagram', 'flowchart LR', 'sequenceDiagram') | ForEach-Object {
  if ($readme.Contains($_)) { throw "El README ya contiene $_; revisar antes de insertar" }
}
```

Expected: exit 0 because the four diagrams are not present yet.

- [ ] **Step 2: Add an overview and database ER diagram after `Principios de cálculo`**

The `erDiagram` must include the 16 concrete tables listed in the design spec, the real FK relationships, the three self-relations, and key fields. Use `bigint` for every `*_cents` field and `decimal` for technical/rate fields. Explain below it that `audit_events`, `external_references`, and `classification_references` are polymorphic through `entity_type + entity_id`, so they intentionally have no database FK to one domain table.

- [ ] **Step 3: Add the class diagram**

The `classDiagram` must contain domain classes `Project`, `Unit`, `Resource`, `ResourcePrice`, `Apu`, `ApuVersion`, `ApuComponent`, `Budget`, `BudgetSection`, `BudgetItem`, and `BudgetAdjustment`, plus the service roles `CostCalculator`, `ReferenceBudgetImporter`, `ApuExcelExporter`, `BudgetExcelExporter`, and `AuditLog`. Show composition/association cardinalities and these operations:

```text
CostCalculator.component_total()
CostCalculator.percentage_total()
CostCalculator.item_total()
ReferenceBudgetImporter.parse_reference_budget()
ReferenceBudgetImporter.import_reference_budget()
ApuExcelExporter.export_selected_apus()
BudgetExcelExporter.export_budget()
```

- [ ] **Step 4: Add the use-case diagram**

Use a `flowchart LR` with actor `Arquitecto / Usuario local`, three system subgraphs (`Configuración`, `Costos y APUs`, `Presupuesto y salida`), and use cases for project, units, resources, price history, APU lifecycle, selective copy, classifications, budget, summary, reference import, Excel exports, and audit queries.

- [ ] **Step 5: Add two sequence diagrams**

The first sequence must show React → FastAPI → PostgreSQL for resource/price creation, APU draft/component calculation/publication, classified budget item creation, publication, summary, and export. The second must show formula/cache workbook reads, reconciliation, integer-cent normalization, idempotency lookup, reuse/create behavior, 85 linked items, and external-reference variance storage.

- [ ] **Step 6: Add short prose explaining formulas and state rules**

Include these formulas in readable Markdown/LaTeX next to the diagrams:

```latex
C_{eq/mo}=Q\times T\times R\times(1+D)
C_{mat/trans}=Q\times P\times(1+D)
PU=C_{directo}+\operatorname{round}(C_{directo}\times i)+C_{otros}
PT=\operatorname{round}(Q_{partida}\times PU)
```

State that an item can only reference a published APU version and that revisions/copies preserve their source links.

- [ ] **Step 7: Commit the README content**

```powershell
git add README.md
git commit -m "docs: explain cost system with Mermaid diagrams"
```

### Task 2: Validate diagram coverage and rendering safety

**Files:**
- Test: `README.md`

**Interfaces:**
- Consumes: the Markdown produced by Task 1.
- Produces: evidence that all requested views exist, fences are balanced, schema names match the code, and Mermaid syntax can be rendered.

- [ ] **Step 1: Verify requested blocks and balanced fences**

Run:

```powershell
$text = Get-Content README.md -Raw
$required = @('erDiagram', 'classDiagram', 'flowchart LR', 'sequenceDiagram')
foreach ($token in $required) { if (-not $text.Contains($token)) { throw "Falta $token" } }
$fences = ([regex]::Matches($text, '```')).Count
if ($fences % 2 -ne 0) { throw "Bloques Markdown desbalanceados" }
```

Expected: exit 0.

- [ ] **Step 2: Compare table names with SQLAlchemy metadata**

Run from `backend`:

```powershell
python -c "from app.core.models import Base; from pathlib import Path; text=Path('../README.md').read_text(encoding='utf-8').casefold(); missing=[t for t in Base.metadata.tables if t.casefold() not in text]; assert not missing, missing; print(len(Base.metadata.tables), 'tablas documentadas')"
```

Expected: `16 tablas documentadas`.

- [ ] **Step 3: Validate Mermaid blocks with Mermaid CLI when available**

Extract each Mermaid fence into `.superpowers/sdd/readme-diagram-N.mmd` and run `mmdc` for every file. If a local CLI is unavailable, use `npx --yes @mermaid-js/mermaid-cli` and render PNGs under `.superpowers/sdd/readme-diagrams/`; these ignored artifacts are only for visual QA.

Expected: every command exits 0 and every diagram produces a non-empty PNG.

- [ ] **Step 4: Inspect the rendered diagrams**

Open all rendered PNGs and confirm labels are readable, relations do not overlap materially, and no diagram is clipped. Correct the README and rerender if needed.

- [ ] **Step 5: Run repository checks**

```powershell
git diff --check
cd backend
python -m pytest -q -p no:cacheprovider --basetemp=../.superpowers/sdd/pytest-readme-diagrams
```

Expected: `git diff --check` exits 0 and all backend tests pass.

- [ ] **Step 6: Commit any validation corrections**

```powershell
git add README.md
git commit -m "docs: verify README system diagrams"
```
