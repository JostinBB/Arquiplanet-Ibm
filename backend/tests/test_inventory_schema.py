from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, select
from sqlalchemy.exc import IntegrityError
import pytest

from app.core.models import Base
from app.inventory.models import (
    InventoryDocument,
    InventoryMovement,
    Warehouse,
    WarehouseProject,
)
from app.locations.models import Canton
from app.projects.models import Project, Unit
from app.resources.models import Resource


def test_inventory_columns_use_exact_types():
    tables = Base.metadata.tables
    assert str(tables["inventory_movements"].c.quantity_delta.type) == "NUMERIC(18, 6)"
    assert isinstance(tables["inventory_movements"].c.unit_cost_cents.type, BigInteger)
    assert "inventory_policy" in tables["resources"].c


def test_project_delete_preserves_published_ledger_links():
    fk = next(iter(Base.metadata.tables["inventory_documents"].c.project_id.foreign_keys))
    assert fk.ondelete == "SET NULL"


def test_resource_patch_rejects_explicit_null_inventory_policy(client):
    unit = client.post(
        "/api/v1/units",
        json={
            "code": "null-policy-unit",
            "name": "Unidad para polÃ­tica nula",
            "symbol": "u",
            "dimension": "count",
            "display_precision": 0,
        },
    ).json()
    resource = client.post(
        "/api/v1/resources",
        json={
            "code": "NULL-POLICY-001",
            "name": "Recurso protegido",
            "category": "material",
            "unit_id": unit["id"],
        },
    ).json()

    response = client.patch(
        f"/api/v1/resources/{resource['id']}",
        json={"inventory_policy": None},
    )

    assert response.status_code == 422
    unchanged = client.get(f"/api/v1/resources/{resource['id']}").json()
    assert unchanged["inventory_policy"] == "stockable"


@pytest.mark.parametrize(
    ("field", "value"),
    (("document_type", "invalid"), ("status", "invalid")),
)
def test_inventory_document_checks_reject_invalid_values(session, field, value):
    document = InventoryDocument(
        display_number=1,
        document_type="receipt",
        status="draft",
        occurred_on=date(2026, 8, 4),
        responsible="Responsable",
    )
    setattr(document, field, value)
    session.add(document)

    with pytest.raises(IntegrityError):
        session.commit()


def _movement_for_constraint_test(session, **overrides) -> InventoryMovement:
    canton = session.scalar(select(Canton).limit(1))
    unit = Unit(
        code="constraint-unit",
        name="Unidad restricciÃ³n",
        symbol="u",
        dimension="count",
    )
    session.add(unit)
    session.flush()
    resource = Resource(
        display_number=1,
        code="CONSTRAINT-MAT-001",
        name="Material restricciÃ³n",
        category="material",
        unit_id=unit.id,
    )
    warehouse = Warehouse(
        display_number=1,
        code="WH-CONSTRAINT-001",
        name="Bodega restricciÃ³n",
        canton_id=canton.id,
    )
    document = InventoryDocument(
        display_number=1,
        document_type="receipt",
        status="draft",
        occurred_on=date(2026, 8, 4),
        responsible="Responsable",
    )
    session.add_all((resource, warehouse, document))
    session.flush()
    values = {
        "document_id": document.id,
        "warehouse_id": warehouse.id,
        "resource_id": resource.id,
        "quantity_delta": Decimal("1"),
    }
    values.update(overrides)
    return InventoryMovement(**values)


@pytest.mark.parametrize(
    ("overrides"),
    (
        {"quantity_delta": Decimal("0")},
        {"unit_cost_cents": -1},
        {"total_cost_cents": -1},
    ),
)
def test_inventory_movement_checks_reject_invalid_values(session, overrides):
    session.add(_movement_for_constraint_test(session, **overrides))

    with pytest.raises(IntegrityError):
        session.commit()


def _warehouse_project_graph(session, *, warehouse_count: int = 1):
    canton = session.scalar(select(Canton).limit(1))
    project = Project(
        display_number=1,
        code="PRJ-INVENTORY-CONSTRAINT",
        name="Proyecto inventario",
        canton_id=canton.id,
        base_date=date(2026, 8, 4),
    )
    warehouses = [
        Warehouse(
            display_number=number,
            code=f"WH-PROJECT-{number}",
            name=f"Bodega proyecto {number}",
            canton_id=canton.id,
        )
        for number in range(1, warehouse_count + 1)
    ]
    session.add_all((project, *warehouses))
    session.flush()
    return project, warehouses


def test_warehouse_project_association_is_unique(session):
    project, warehouses = _warehouse_project_graph(session)
    association = {
        "warehouse_id": warehouses[0].id,
        "project_id": project.id,
        "is_default": False,
    }
    session.add_all((WarehouseProject(**association), WarehouseProject(**association)))

    with pytest.raises(IntegrityError):
        session.commit()


def test_project_has_only_one_default_warehouse(session):
    project, warehouses = _warehouse_project_graph(session, warehouse_count=2)
    session.add_all(
        WarehouseProject(
            warehouse_id=warehouse.id,
            project_id=project.id,
            is_default=True,
        )
        for warehouse in warehouses
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_resource_api_defaults_inventory_policy_by_category(client):
    unit = client.post(
        "/api/v1/units",
        json={
            "code": "inventory-unit",
            "name": "Unidad inventario",
            "symbol": "u",
            "dimension": "count",
            "display_precision": 0,
        },
    ).json()

    policies = {}
    for number, category in enumerate(("material", "labor", "transport", "equipment", "auxiliary"), start=1):
        response = client.post(
            "/api/v1/resources",
            json={
                "code": f"INV-{number}",
                "name": category,
                "category": category,
                "unit_id": unit["id"],
            },
        )
        assert response.status_code == 201, response.text
        policies[category] = response.json()["inventory_policy"]

    assert policies == {
        "material": "stockable",
        "labor": "non_stock",
        "transport": "non_stock",
        "equipment": "non_stock",
        "auxiliary": "stockable",
    }


def test_direct_orm_resource_uses_category_inventory_policy_default(client, session):
    unit = client.post(
        "/api/v1/units",
        json={
            "code": "direct-policy-unit",
            "name": "Unidad directa",
            "symbol": "u",
            "dimension": "count",
            "display_precision": 0,
        },
    ).json()
    resource = Resource(
        code="DIRECT-LABOR-001",
        name="Mano de obra directa",
        category="labor",
        unit_id=UUID(unit["id"]),
    )

    session.add(resource)
    session.commit()

    assert resource.inventory_policy == "non_stock"


def test_canton_level_warehouse_name_is_unique(session):
    canton = session.scalar(select(Canton).limit(1))
    session.add(Warehouse(display_number=1, code="WH-CANTON-001", name="Central", canton_id=canton.id))
    session.commit()
    session.add(Warehouse(display_number=2, code="WH-CANTON-002", name="Central", canton_id=canton.id))

    with pytest.raises(IntegrityError):
        session.commit()


def test_resource_policy_cannot_change_after_posted_movement(client, session):
    unit = client.post(
        "/api/v1/units",
        json={
            "code": "posted-inventory-unit",
            "name": "Unidad inventario publicado",
            "symbol": "u",
            "dimension": "count",
            "display_precision": 0,
        },
    ).json()
    resource = client.post(
        "/api/v1/resources",
        json={
            "code": "POSTED-MAT-001",
            "name": "Material publicado",
            "category": "material",
            "unit_id": unit["id"],
        },
    ).json()
    canton = session.scalar(select(Canton).limit(1))
    warehouse = Warehouse(display_number=1, code="WH-001", name="Bodega", canton_id=canton.id)
    document = InventoryDocument(
        display_number=1,
        document_type="receipt",
        status="posted",
        occurred_on=date(2026, 8, 4),
        responsible="Responsable",
    )
    session.add_all((warehouse, document))
    session.flush()
    session.add(
        InventoryMovement(
            document_id=document.id,
            warehouse_id=warehouse.id,
            resource_id=UUID(resource["id"]),
            quantity_delta=Decimal("1"),
        )
    )
    session.commit()

    response = client.patch(
        f"/api/v1/resources/{resource['id']}",
        json={"inventory_policy": "returnable"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_INVENTORY_POSTED"
