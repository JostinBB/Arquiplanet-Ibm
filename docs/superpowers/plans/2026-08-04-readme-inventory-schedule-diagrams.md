# README Inventory and Schedule Diagrams Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make README the accurate, ordered entry point for the implemented cost, warehouse and schedule system, including all requested diagrams.

**Architecture:** Keep quick start and the architect workflow first; place technical Mermaid diagrams after operational guidance. Every diagram must use real implemented table/class/endpoint names and explicitly identify deliberate polymorphic references.

**Tech Stack:** Markdown, Mermaid, LaTeX, GitHub rendering.

## Global Constraints

- Do not describe inventory or schedule records that are absent from code/migrations.
- Use Spanish user-facing names and English exact implementation identifiers.
- Keep money/Decimal rules and Excel isolation explicit.
- Include architecture, ER/database, classes, use cases and sequence diagrams.

---

### Task 1: Reorder and update README with all diagrams

**Files:**
- Modify: `README.md`
- Create: `THIRD_PARTY_NOTICES.md`

**Interfaces:**
- Consumes final schemas/routes from inventory and schedule plans.
- Produces the repository landing documentation requested by the user.

- [ ] **Step 1: Capture real implementation names**

Run:

```powershell
rg -n "__tablename__|include_router|@router" backend/app
rg -n "path=|navigation" frontend/src/app/App.tsx frontend/src/shared/components/AppShell.tsx
```

Expected: an exact list of current tables, routes and navigation labels.

- [ ] **Step 2: Put the operational README in this order**

1. Purpose and local-only status.
2. Quick start with `INICIAR-DEMO.bat`.
3. Architect workflow: Proyecto → Recursos/Precios → APU → Presupuesto → Almacén → Cronograma → Exportar.
4. Exact calculation and inventory rules.
5. Architecture diagram.
6. ER/database 3FN diagram.
7. Class diagram.
8. Use-case diagram.
9. Cost-to-budget operational sequence.
10. Inventory receipt/transfer/consumption/return sequence.
11. Budget-to-schedule/baseline/progress/Last Planner sequence.
12. Docker, development, tests, migrations and backup.
13. Scope and third-party notices.

- [ ] **Step 3: Draw diagrams from real entities**

The architecture diagram shows Browser → Nginx/React → FastAPI modules → PostgreSQL and output files. The ER diagram includes every existing cost table plus `warehouses`, `warehouse_projects`, `inventory_documents`, `inventory_movements`, all schedule/calendar/baseline/progress/Last Planner tables and their real FK cardinalities. The class diagram mirrors the same aggregates and pure calculator modules.

Use-case actors/actions must include global/project/warehouse stock query, receipt, transfer, consumption, return, schedule generation from selected items, dependencies, baseline, progress, constraints, commitments and PPC.

- [ ] **Step 4: Add exact sequence diagrams**

Inventory sequence must show draft document, validation, warehouse locks, posted signed movements, insufficient-stock rollback and reversal. Schedule sequence must show published-budget validation, selected items, Decimal duration, CPM, baseline copy, append-only progress and PPC.

- [ ] **Step 5: Record provenance without making unsupported license claims**

`THIRD_PARTY_NOTICES.md` records OpenConstructionERP repository URL and audited commit as a functional reference. State that Arquiplanet implementation is original unless a later commit explicitly identifies copied code and its commercial-license notice.

- [ ] **Step 6: Verify documentation**

Run:

```powershell
rg -n "propuesto|TBD|TODO|float" README.md THIRD_PARTY_NOTICES.md
git diff --check
```

Expected: no proposed/unimplemented language, no placeholders, `float` only appears in prohibitions, and no whitespace errors.

- [ ] **Step 7: Commit**

```powershell
git add README.md THIRD_PARTY_NOTICES.md
git commit -m "docs: explain inventory schedule and system diagrams"
```
