from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, select
from sqlalchemy.exc import IntegrityError
import pytest

from app.core.models import Base
from app.inventory.models import InventoryDocument, InventoryMovement, Warehouse
from app.locations.models import Canton
from app.resources.models import Resource


def test_inventory_columns_use_exact_types():
    tables = Base.metadata.tables
    assert str(tables["inventory_movements"].c.quantity_delta.type) == "NUMERIC(18, 6)"
    assert isinstance(tables["inventory_movements"].c.unit_cost_cents.type, BigInteger)
    assert "inventory_policy" in tables["resources"].c


def test_project_delete_preserves_published_ledger_links():
    fk = next(iter(Base.metadata.tables["inventory_documents"].c.project_id.foreign_keys))
    assert fk.ondelete == "SET NULL"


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
            quantity_delta=1,
        )
    )
    session.commit()

    response = client.patch(
        f"/api/v1/resources/{resource['id']}",
        json={"inventory_policy": "returnable"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_INVENTORY_POSTED"
