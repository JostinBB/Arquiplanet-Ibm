from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.apus.models import Apu, ApuVersion
from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.core.models import AuditEvent
from app.inventory import repository as inventory_repository
from app.inventory import service as inventory_service
from app.inventory.models import (
    InventoryDocument,
    InventoryMovement,
    Warehouse,
    WarehouseProject,
)
from app.locations.models import Canton
from app.resources.models import Resource


@dataclass(frozen=True)
class InventorySeed:
    project_id: str
    canton_id: str
    central_id: str
    site_id: str
    material_id: str
    labor_id: str
    returnable_id: str
    unit_id: str


@pytest.fixture
def inventory_seed(client, session) -> InventorySeed:
    canton = session.scalar(select(Canton).order_by(Canton.name))
    project = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-INVENTORY",
            "name": "Obra inventario",
            "canton_id": str(canton.id),
            "base_date": "2026-08-04",
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    unit = client.post(
        "/api/v1/units",
        json={
            "code": "inventory-unit-api",
            "name": "Unidad inventario API",
            "symbol": "u",
            "dimension": "count",
            "display_precision": 6,
        },
    )
    assert unit.status_code == 201, unit.text

    resource_ids = {}
    for code, name, category, policy in (
        ("MAT-INV-API", "Material inventario", "material", "stockable"),
        ("LAB-INV-API", "Mano de obra inventario", "labor", "non_stock"),
        ("RET-INV-API", "Herramienta retornable", "equipment", "returnable"),
    ):
        response = client.post(
            "/api/v1/resources",
            json={
                "code": code,
                "name": name,
                "category": category,
                "inventory_policy": policy,
                "unit_id": unit.json()["id"],
            },
        )
        assert response.status_code == 201, response.text
        resource_ids[policy] = response.json()["id"]

    central = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Bodega central API",
            "canton_id": str(canton.id),
            "project_ids": [project_id],
        },
    )
    assert central.status_code == 201, central.text
    site = client.post(
        "/api/v1/warehouses",
        json={
            "name": "Bodega de obra API",
            "canton_id": str(canton.id),
            "project_ids": [project_id],
            "default_project_id": project_id,
        },
    )
    assert site.status_code == 201, site.text

    return InventorySeed(
        project_id=project_id,
        canton_id=str(canton.id),
        central_id=central.json()["id"],
        site_id=site.json()["id"],
        material_id=resource_ids["stockable"],
        labor_id=resource_ids["non_stock"],
        returnable_id=resource_ids["returnable"],
        unit_id=unit.json()["id"],
    )


def create_document(client, document_type, movements, *, project_id=None, reason=None):
    response = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": document_type,
            "project_id": project_id,
            "occurred_on": "2026-08-04",
            "reference": f"TEST-{document_type}",
            "responsible": "Responsable de obra",
            "reason": reason,
        },
    )
    assert response.status_code == 201, response.text
    document = response.json()
    for movement in movements:
        added = client.post(
            f"/api/v1/inventory/documents/{document['id']}/movements",
            json=movement,
        )
        assert added.status_code == 201, added.text
    return client.get(f"/api/v1/inventory/documents/{document['id']}").json()


def create_and_post(client, document_type, movements, *, project_id=None, reason=None):
    if document_type in ("receipt", "adjustment_in"):
        movements = [
            {"unit_cost_cents": 1, **movement}
            if movement.get("unit_cost_cents") is None
            else movement
            for movement in movements
        ]
    document = create_document(
        client,
        document_type,
        movements,
        project_id=project_id,
        reason=reason,
    )
    response = client.post(f"/api/v1/inventory/documents/{document['id']}/post")
    assert response.status_code == 200, response.text
    return response.json()


def balance_of(rows, warehouse_id, resource_id=None):
    matches = [
        row
        for row in rows
        if row["warehouse_id"] == warehouse_id
        and (resource_id is None or row["resource_id"] == resource_id)
    ]
    assert len(matches) == 1
    return matches[0]["quantity"]


def test_consumption_freezes_weighted_average_cost(client, inventory_seed):
    for unit_cost_cents in (100, 200):
        create_and_post(
            client,
            "receipt",
            [{
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "10.000000",
                "unit_cost_cents": unit_cost_cents,
            }],
        )

    consumption = create_and_post(
        client,
        "consumption",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "-4.000000",
        }],
        project_id=inventory_seed.project_id,
    )

    movement = consumption["movements"][0]
    assert movement["unit_cost_cents"] == 150
    assert movement["total_cost_cents"] == 600


def test_receipt_without_cost_is_rejected(client, inventory_seed):
    receipt = create_document(
        client,
        "receipt",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "1.000000",
        }],
    )

    response = client.post(f"/api/v1/inventory/documents/{receipt['id']}/post")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVENTORY_COST_REQUIRED"


def test_reversal_copies_frozen_weighted_average_cost(client, session, inventory_seed):
    create_and_post(
        client,
        "receipt",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "10.000000",
            "unit_cost_cents": 150,
        }],
    )
    original = create_and_post(
        client,
        "consumption",
        [{
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "quantity_delta": "-4.000000",
        }],
        project_id=inventory_seed.project_id,
    )

    reversal_response = client.post(
        f"/api/v1/inventory/documents/{original['id']}/reverse",
        json={"reason": "Corrección de costo"},
    )

    assert reversal_response.status_code == 200, reversal_response.text
    reversal = reversal_response.json()
    assert reversal["movements"][0]["unit_cost_cents"] == 150
    assert reversal["movements"][0]["total_cost_cents"] == 600

    session.delete(session.get(InventoryDocument, UUID(reversal["id"])))
    session.flush()
    session.delete(session.get(InventoryDocument, UUID(original["id"])))
    session.commit()


def test_create_document_with_movements_is_atomic(client, session, inventory_seed):
    response = client.post(
        "/api/v1/inventory/documents/with-movements",
        json={
            "document": {
                "document_type": "transfer",
                "project_id": inventory_seed.project_id,
                "occurred_on": "2026-08-04",
                "reference": "TRASLADO-ATOMICO",
                "responsible": "Responsable de obra",
                "reason": None,
            },
            "movements": [
                {
                    "warehouse_id": inventory_seed.central_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "-2.500000",
                    "sort_order": 0,
                },
                {
                    "warehouse_id": inventory_seed.site_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "2.500000",
                    "sort_order": 1,
                },
            ],
        },
    )

    assert response.status_code == 201, response.text
    document = response.json()
    assert document["status"] == "draft"
    assert document["row_version"] == 3
    assert [row["quantity_delta"] for row in document["movements"]] == [
        "-2.500000",
        "2.500000",
    ]
    assert session.scalar(select(func.count()).select_from(InventoryDocument)) == 1
    assert session.scalar(select(func.count()).select_from(InventoryMovement)) == 2


def test_atomic_document_prelocks_all_warehouses_in_one_deterministic_batch(
    client, inventory_seed, monkeypatch
):
    locked_sets: list[set[UUID]] = []
    original_lock = inventory_repository.lock_warehouses

    def tracking_lock(session, warehouse_ids):
        locked_sets.append(set(warehouse_ids))
        return original_lock(session, warehouse_ids)

    monkeypatch.setattr(inventory_repository, "lock_warehouses", tracking_lock)

    response = client.post(
        "/api/v1/inventory/documents/with-movements",
        json={
            "document": {
                "document_type": "transfer",
                "occurred_on": "2026-08-04",
                "responsible": "Responsable de obra",
            },
            "movements": [
                {
                    "warehouse_id": inventory_seed.site_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "-1.000000",
                },
                {
                    "warehouse_id": inventory_seed.central_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "1.000000",
                },
            ],
        },
    )

    assert response.status_code == 201, response.text
    assert locked_sets == [
        {UUID(inventory_seed.central_id), UUID(inventory_seed.site_id)}
    ]


def test_atomic_document_uses_counter_before_warehouse_locks(
    client, inventory_seed, monkeypatch
):
    lock_order: list[str] = []
    original_create = inventory_service._create_document
    original_lock = inventory_repository.lock_warehouses

    def tracking_create(session, data, correlation_id):
        lock_order.append("counter")
        return original_create(session, data, correlation_id)

    def tracking_lock(session, warehouse_ids):
        lock_order.append("warehouses")
        return original_lock(session, warehouse_ids)

    monkeypatch.setattr(inventory_service, "_create_document", tracking_create)
    monkeypatch.setattr(inventory_repository, "lock_warehouses", tracking_lock)

    response = client.post(
        "/api/v1/inventory/documents/with-movements",
        json={
            "document": {
                "document_type": "receipt",
                "occurred_on": "2026-08-04",
                "responsible": "Responsable de obra",
            },
            "movements": [
                {
                    "warehouse_id": inventory_seed.central_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "1.000000",
                }
            ],
        },
    )

    assert response.status_code == 201, response.text
    assert lock_order == ["counter", "warehouses"]


def test_create_document_with_movements_rolls_back_everything_on_line_error(
    client, session, inventory_seed
):
    response = client.post(
        "/api/v1/inventory/documents/with-movements",
        json={
            "document": {
                "document_type": "receipt",
                "occurred_on": "2026-08-04",
                "responsible": "Responsable de obra",
            },
            "movements": [
                {
                    "warehouse_id": inventory_seed.central_id,
                    "resource_id": inventory_seed.material_id,
                    "quantity_delta": "1.000000",
                    "sort_order": 0,
                },
                {
                    "warehouse_id": inventory_seed.central_id,
                    "resource_id": inventory_seed.labor_id,
                    "quantity_delta": "1.000000",
                    "sort_order": 1,
                },
            ],
        },
    )

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVENTORY_RESOURCE_NON_STOCK"
    assert not session.in_transaction()
    assert session.scalar(select(func.count()).select_from(InventoryDocument)) == 0
    assert session.scalar(select(func.count()).select_from(InventoryMovement)) == 0
    assert session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.entity_type == "inventory_document")
    ) == 0


def test_archive_warehouse_with_zero_balance_preserves_posted_history(
    client, session, inventory_seed
):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "3.000000",
            }
        ],
    )
    create_and_post(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-3.000000",
            }
        ],
    )

    response = client.post(f"/api/v1/warehouses/{inventory_seed.central_id}/archive")

    assert response.status_code == 200, response.text
    assert response.json()["archived_at"] is not None
    assert response.json()["row_version"] == 2
    assert inventory_seed.central_id not in {
        warehouse["id"] for warehouse in client.get("/api/v1/warehouses").json()
    }
    session.expire_all()
    archived = session.get(Warehouse, UUID(inventory_seed.central_id))
    assert archived is not None
    assert archived.archived_at is not None
    assert session.scalar(
        select(func.count())
        .select_from(InventoryMovement)
        .where(InventoryMovement.warehouse_id == UUID(inventory_seed.central_id))
    ) == 2
    archived_event = session.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_type == "warehouse",
            AuditEvent.entity_id == UUID(inventory_seed.central_id),
            AuditEvent.action == "archive",
        )
    )
    assert archived_event is not None
    assert archived_event.before_values["archived_at"] is None
    assert archived_event.after_values["archived_at"] is not None

    repeated = client.post(f"/api/v1/warehouses/{inventory_seed.central_id}/archive")
    assert repeated.status_code == 404
    assert repeated.json()["error"]["code"] == "WAREHOUSE_NOT_FOUND"


def test_archive_warehouse_rejects_nonzero_published_balance(
    client, session, inventory_seed
):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "0.000001",
            }
        ],
    )

    response = client.post(f"/api/v1/warehouses/{inventory_seed.central_id}/archive")

    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "WAREHOUSE_HAS_STOCK"
    assert "existencias" in response.json()["error"]["message"].lower()
    assert not session.in_transaction()
    assert inventory_seed.central_id in {
        warehouse["id"] for warehouse in client.get("/api/v1/warehouses").json()
    }


def test_archive_warehouse_rejects_draft_references(client, session, inventory_seed):
    create_document(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "1.000000",
            }
        ],
    )

    response = client.post(f"/api/v1/warehouses/{inventory_seed.central_id}/archive")

    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "WAREHOUSE_HAS_DRAFT_DOCUMENTS"
    assert "borrador" in response.json()["error"]["message"].lower()
    assert not session.in_transaction()
    assert session.get(Warehouse, UUID(inventory_seed.central_id)).archived_at is None


def test_archive_warehouse_returns_404_for_unknown_id(client):
    response = client.post(f"/api/v1/warehouses/{uuid4()}/archive")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WAREHOUSE_NOT_FOUND"


def test_archive_warehouse_clears_its_default_project_flag(
    client, session, inventory_seed
):
    response = client.post(f"/api/v1/warehouses/{inventory_seed.site_id}/archive")

    assert response.status_code == 200, response.text
    assert response.json()["default_project_id"] is None
    association = session.scalar(
        select(WarehouseProject).where(
            WarehouseProject.warehouse_id == UUID(inventory_seed.site_id),
            WarehouseProject.project_id == UUID(inventory_seed.project_id),
        )
    )
    assert association is not None
    assert association.is_default is False


def test_reversal_cannot_restore_stock_into_an_archived_warehouse(
    client, session, inventory_seed
):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "3.000000",
            }
        ],
    )
    consumption = create_and_post(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-3.000000",
            }
        ],
    )
    archived = client.post(
        f"/api/v1/warehouses/{inventory_seed.central_id}/archive"
    )
    assert archived.status_code == 200, archived.text

    response = client.post(
        f"/api/v1/inventory/documents/{consumption['id']}/reverse",
        json={"reason": "Corrección posterior"},
    )

    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "INVENTORY_WAREHOUSE_ARCHIVED"
    session.expire_all()
    assert session.get(
        InventoryDocument, UUID(consumption["id"])
    ).status == "posted"
    assert session.scalar(
        select(func.count())
        .select_from(InventoryDocument)
        .where(InventoryDocument.document_type == "reversal")
    ) == 0


def test_receipt_transfer_consumption_and_return_reconcile(client, inventory_seed):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "10.500000",
                "unit_cost_cents": 725,
            }
        ],
    )
    create_and_post(
        client,
        "transfer",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-4.250000",
            },
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "4.250000",
            },
        ],
        project_id=inventory_seed.project_id,
    )

    transferred = client.get("/api/v1/inventory/balances").json()
    assert balance_of(transferred, inventory_seed.central_id) == "6.250000"
    assert balance_of(transferred, inventory_seed.site_id) == "4.250000"
    assert sum(Decimal(row["quantity"]) for row in transferred) == Decimal("10.500000")

    create_and_post(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-1.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    create_and_post(
        client,
        "return",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-0.750000",
            },
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "0.750000",
            },
        ],
        project_id=inventory_seed.project_id,
    )

    final = client.get("/api/v1/inventory/balances").json()
    assert balance_of(final, inventory_seed.central_id) == "7.000000"
    assert balance_of(final, inventory_seed.site_id) == "2.500000"
    assert sum(Decimal(row["quantity"]) for row in final) == Decimal("9.500000")


def test_non_stock_and_negative_balance_are_rejected(client, session, inventory_seed):
    draft = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": "receipt",
            "occurred_on": "2026-08-04",
            "responsible": "Responsable",
        },
    ).json()
    labor = client.post(
        f"/api/v1/inventory/documents/{draft['id']}/movements",
        json={
            "warehouse_id": inventory_seed.central_id,
            "resource_id": inventory_seed.labor_id,
            "quantity_delta": "1.000000",
        },
    )
    assert labor.status_code == 422
    assert labor.json()["error"]["code"] == "INVENTORY_RESOURCE_NON_STOCK"

    consumption = create_document(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-0.000001",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    response = client.post(f"/api/v1/inventory/documents/{consumption['id']}/post")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVENTORY_INSUFFICIENT_STOCK"
    assert not session.in_transaction()
    assert client.get("/api/v1/inventory/balances").json() == []


def test_transfer_shape_must_be_matched_and_opposite(client, inventory_seed):
    transfer = create_document(
        client,
        "transfer",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-2.000000",
            },
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "1.999999",
            },
        ],
    )

    response = client.post(f"/api/v1/inventory/documents/{transfer['id']}/post")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_DOCUMENT_SHAPE_INVALID"


def test_posted_document_is_immutable_and_reversal_is_audited(
    client, session, inventory_seed
):
    posted = create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.returnable_id,
                "quantity_delta": "2.000000",
                "unit_cost_cents": 251,
            }
        ],
    )
    movement = posted["movements"][0]
    assert movement["total_cost_cents"] == 502

    patch = client.patch(
        f"/api/v1/inventory/documents/{posted['id']}",
        json={"reference": "NO-SE-PUEDE"},
    )
    delete = client.delete(
        f"/api/v1/inventory/documents/{posted['id']}/movements/{movement['id']}"
    )
    assert patch.status_code == 409
    assert delete.status_code == 409
    assert patch.json()["error"]["code"] == "INVENTORY_DOCUMENT_IMMUTABLE"

    reversed_response = client.post(
        f"/api/v1/inventory/documents/{posted['id']}/reverse",
        json={"reason": "CorrecciÃ³n de prueba"},
    )
    assert reversed_response.status_code == 200, reversed_response.text
    reversal = reversed_response.json()
    assert reversal["document_type"] == "reversal"
    assert reversal["status"] == "posted"
    assert reversal["reverses_document_id"] == posted["id"]
    assert reversal["movements"][0]["quantity_delta"] == "-2.000000"
    assert client.get(f"/api/v1/inventory/documents/{posted['id']}").json()["status"] == "reversed"
    assert client.get("/api/v1/inventory/balances").json() == []

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "inventory_document"},
    ).json()
    assert {event["action"] for event in events} >= {"create", "post", "reverse"}

    # SQLite enforces the existing self-referential RESTRICT FK while drop_all runs.
    # Remove this test's graph in dependency order so the shared fixture can tear down.
    session.delete(session.get(InventoryDocument, UUID(reversal["id"])))
    session.flush()
    session.delete(session.get(InventoryDocument, UUID(posted["id"])))
    session.commit()


def test_balance_filters_include_names_unit_policy_and_exact_quantity(client, inventory_seed):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "0.000001",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.returnable_id,
                "quantity_delta": "1.000000",
            }
        ],
    )

    response = client.get(
        "/api/v1/inventory/balances",
        params={
            "project_id": inventory_seed.project_id,
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json() == [
        {
            "warehouse_id": inventory_seed.site_id,
            "warehouse_name": "Bodega de obra API",
            "resource_id": inventory_seed.material_id,
            "resource_name": "Material inventario",
            "unit_symbol": "u",
            "inventory_policy": "stockable",
            "project_ids": [inventory_seed.project_id],
            "quantity": "0.000001",
        }
    ]


@pytest.mark.parametrize(
    "movement",
    (
        {"quantity_delta": "0.000000"},
        {"quantity_delta": "1.0000001"},
        {"quantity_delta": "1000000000000.000000"},
        {"quantity_delta": "1.000000", "unit_cost_cents": -1},
        {"quantity_delta": "1.000000", "unit_cost_cents": "725"},
        {"quantity_delta": "1.000000", "sort_order": True},
        {
            "quantity_delta": "999999999999.999999",
            "unit_cost_cents": 9_223_372_036_854_775_807,
        },
        {"quantity_delta": "1.000000", "unexpected": "field"},
    ),
)
def test_movement_payload_is_strict(client, inventory_seed, movement):
    draft = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": "receipt",
            "occurred_on": "2026-08-04",
            "responsible": "Responsable",
        },
    ).json()
    response = client.post(
        f"/api/v1/inventory/documents/{draft['id']}/movements",
        json={
            "warehouse_id": inventory_seed.central_id,
            "resource_id": inventory_seed.material_id,
            **movement,
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_explicit_null_is_rejected_for_required_patch_fields(client, inventory_seed):
    warehouse = client.patch(
        f"/api/v1/warehouses/{inventory_seed.central_id}",
        json={"name": None},
    )
    document = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": "receipt",
            "occurred_on": "2026-08-04",
            "responsible": "Responsable",
        },
    ).json()
    occurred_on = client.patch(
        f"/api/v1/inventory/documents/{document['id']}",
        json={"occurred_on": None},
    )
    responsible = client.patch(
        f"/api/v1/inventory/documents/{document['id']}",
        json={"responsible": None},
    )

    assert warehouse.status_code == 422
    assert occurred_on.status_code == 422
    assert responsible.status_code == 422
    assert warehouse.json()["error"]["code"] == "VALIDATION_ERROR"


def test_warehouse_name_cannot_be_only_whitespace(client, inventory_seed):
    response = client.post(
        "/api/v1/warehouses",
        json={"name": "   ", "canton_id": inventory_seed.canton_id},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def _create_budget_item(session, inventory_seed, project_id: UUID, suffix: str) -> BudgetItem:
    apu = Apu(
        display_number=100,
        code=f"APU-INV-{suffix}",
        name=f"APU inventario {suffix}",
        output_unit_id=UUID(inventory_seed.unit_id),
        scope="general",
        status="published",
    )
    session.add(apu)
    session.flush()
    version = ApuVersion(
        apu_id=apu.id,
        version_number=1,
        status="published",
        base_date=date(2026, 8, 4),
    )
    budget = Budget(
        display_number=100,
        project_id=project_id,
        code=f"BUD-INV-{suffix}",
        name=f"Presupuesto inventario {suffix}",
        base_date=date(2026, 8, 4),
    )
    session.add_all((version, budget))
    session.flush()
    section = BudgetSection(
        budget_id=budget.id,
        code=f"SEC-{suffix}",
        name="SecciÃ³n inventario",
        classification="preliminares",
    )
    session.add(section)
    session.flush()
    item = BudgetItem(
        section_id=section.id,
        code=f"ITEM-{suffix}",
        description="Partida inventario",
        quantity=Decimal("1.000000"),
        unit_id=UUID(inventory_seed.unit_id),
        apu_version_id=version.id,
        unit_price_cents=100,
    )
    session.add(item)
    session.commit()
    return item


def test_budget_item_is_only_valid_for_consumption_in_same_project(
    client, session, inventory_seed
):
    item = _create_budget_item(
        session, inventory_seed, UUID(inventory_seed.project_id), "SAME"
    )
    receipt = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": "receipt",
            "project_id": inventory_seed.project_id,
            "occurred_on": "2026-08-04",
            "responsible": "Responsable",
        },
    ).json()

    response = client.post(
        f"/api/v1/inventory/documents/{receipt['id']}/movements",
        json={
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "budget_item_id": str(item.id),
            "quantity_delta": "1.000000",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_BUDGET_ITEM_INVALID"


def test_budget_item_from_another_project_is_rejected(client, session, inventory_seed):
    other_project = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-INVENTORY-OTHER",
            "name": "Otra obra inventario",
            "canton_id": inventory_seed.canton_id,
            "base_date": "2026-08-04",
        },
    ).json()
    item = _create_budget_item(
        session, inventory_seed, UUID(other_project["id"]), "OTHER"
    )
    consumption = client.post(
        "/api/v1/inventory/documents",
        json={
            "document_type": "consumption",
            "project_id": inventory_seed.project_id,
            "occurred_on": "2026-08-04",
            "responsible": "Responsable",
        },
    ).json()

    response = client.post(
        f"/api/v1/inventory/documents/{consumption['id']}/movements",
        json={
            "warehouse_id": inventory_seed.site_id,
            "resource_id": inventory_seed.material_id,
            "budget_item_id": str(item.id),
            "quantity_delta": "-1.000000",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_BUDGET_ITEM_INVALID"


def test_reversal_handles_mixed_nullable_budget_item_links(client, session, inventory_seed):
    item = _create_budget_item(
        session, inventory_seed, UUID(inventory_seed.project_id), "MIXED"
    )
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "2.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    consumption = create_and_post(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "budget_item_id": str(item.id),
                "quantity_delta": "-1.000000",
            },
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-1.000000",
            },
        ],
        project_id=inventory_seed.project_id,
    )

    response = client.post(
        f"/api/v1/inventory/documents/{consumption['id']}/reverse",
        json={"reason": "Restaurar consumo"},
    )

    assert response.status_code == 200, response.text
    balances = client.get("/api/v1/inventory/balances").json()
    assert balance_of(
        balances, inventory_seed.site_id, inventory_seed.material_id
    ) == "2.000000"

    reversal = response.json()
    session.delete(session.get(InventoryDocument, UUID(reversal["id"])))
    session.flush()
    session.delete(session.get(InventoryDocument, UUID(consumption["id"])))
    session.commit()


def test_consumption_project_update_cannot_invalidate_budget_link(
    client, session, inventory_seed
):
    item = _create_budget_item(
        session, inventory_seed, UUID(inventory_seed.project_id), "PATCH-LINK"
    )
    consumption = create_document(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "budget_item_id": str(item.id),
                "quantity_delta": "-1.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )

    response = client.patch(
        f"/api/v1/inventory/documents/{consumption['id']}",
        json={"project_id": None},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_BUDGET_ITEM_INVALID"
    unchanged = client.get(
        f"/api/v1/inventory/documents/{consumption['id']}"
    ).json()
    assert unchanged["project_id"] == inventory_seed.project_id


def test_post_revalidates_legacy_budget_link_ownership(client, session, inventory_seed):
    item = _create_budget_item(
        session, inventory_seed, UUID(inventory_seed.project_id), "POST-LINK"
    )
    consumption = create_document(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "budget_item_id": str(item.id),
                "quantity_delta": "-1.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    other_project = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-INVENTORY-LEGACY",
            "name": "Obra legado inventario",
            "canton_id": inventory_seed.canton_id,
            "base_date": "2026-08-04",
        },
    ).json()
    document = session.get(InventoryDocument, UUID(consumption["id"]))
    document.project_id = UUID(other_project["id"])
    session.commit()

    response = client.post(
        f"/api/v1/inventory/documents/{consumption['id']}/post"
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_BUDGET_ITEM_INVALID"


def test_post_rejects_resource_changed_to_non_stock_after_draft_line(
    client, inventory_seed
):
    receipt = create_document(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "1.000000",
            }
        ],
    )
    changed = client.patch(
        f"/api/v1/resources/{inventory_seed.material_id}",
        json={"inventory_policy": "non_stock"},
    )
    assert changed.status_code == 200, changed.text

    response = client.post(f"/api/v1/inventory/documents/{receipt['id']}/post")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_RESOURCE_NON_STOCK"
    assert client.get("/api/v1/inventory/balances").json() == []


def test_resource_with_published_stock_cannot_be_archived(client, inventory_seed):
    create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "5.000000",
            }
        ],
    )

    response = client.post(f"/api/v1/resources/{inventory_seed.material_id}/archive")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_HAS_STOCK"
    assert client.get(f"/api/v1/resources/{inventory_seed.material_id}").status_code == 200


def test_resource_can_be_archived_after_published_stock_is_reversed(
    client, session, inventory_seed
):
    posted = create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "5.000000",
            }
        ],
    )
    reversed_response = client.post(
        f"/api/v1/inventory/documents/{posted['id']}/reverse",
        json={"reason": "La entrada se registró por error"},
    )
    assert reversed_response.status_code == 200, reversed_response.text

    response = client.post(f"/api/v1/resources/{inventory_seed.material_id}/archive")

    assert response.status_code == 200, response.text
    assert response.json()["archived_at"] is not None

    reversal = reversed_response.json()
    session.delete(session.get(InventoryDocument, UUID(reversal["id"])))
    session.flush()
    session.delete(session.get(InventoryDocument, UUID(posted["id"])))
    session.commit()


def test_post_rejects_resource_archived_after_draft_line(client, inventory_seed):
    receipt = create_document(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "1.000000",
            }
        ],
    )
    archived = client.post(f"/api/v1/resources/{inventory_seed.material_id}/archive")
    assert archived.status_code == 200, archived.text

    response = client.post(f"/api/v1/inventory/documents/{receipt['id']}/post")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVENTORY_RESOURCE_ARCHIVED"
    assert client.get("/api/v1/inventory/balances").json() == []


@pytest.mark.parametrize("reason", (None, "   "))
def test_adjustment_requires_nonblank_reason_at_post(client, inventory_seed, reason):
    adjustment = create_document(
        client,
        "adjustment_in",
        [
            {
                "warehouse_id": inventory_seed.central_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "1.000000",
            }
        ],
        reason=reason,
    )

    response = client.post(
        f"/api/v1/inventory/documents/{adjustment['id']}/post"
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVENTORY_ADJUSTMENT_REASON_REQUIRED"


def test_project_deletion_removes_drafts_but_preserves_posted_ledger(client, session, inventory_seed):
    posted = create_and_post(
        client,
        "receipt",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "3.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )
    draft = create_document(
        client,
        "consumption",
        [
            {
                "warehouse_id": inventory_seed.site_id,
                "resource_id": inventory_seed.material_id,
                "quantity_delta": "-1.000000",
            }
        ],
        project_id=inventory_seed.project_id,
    )

    response = client.delete(f"/api/v1/projects/{inventory_seed.project_id}")

    assert response.status_code == 204, response.text
    session.expire_all()
    published = session.get(InventoryDocument, UUID(posted["id"]))
    assert published is not None
    assert published.project_id is None
    assert session.get(InventoryDocument, UUID(draft["id"])) is None
    assert session.scalar(
        select(func.count())
        .select_from(InventoryMovement)
        .where(InventoryMovement.document_id == UUID(posted["id"]))
    ) == 1
    assert session.scalar(
        select(func.count())
        .select_from(WarehouseProject)
        .where(WarehouseProject.project_id == UUID(inventory_seed.project_id))
    ) == 0
    balances = client.get("/api/v1/inventory/balances").json()
    assert balance_of(balances, inventory_seed.site_id) == "3.000000"
