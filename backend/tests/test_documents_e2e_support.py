from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.documents.dependencies import get_document_storage
from app.documents.storage import LocalDocumentStorage


E2E_FIXTURES = (
    Path(__file__).resolve().parents[2] / "frontend" / "e2e" / "fixtures"
)
PDF_FIXTURE = E2E_FIXTURES / "plano-demo.pdf"
IFC_FIXTURE = E2E_FIXTURES / "modelo-demo.ifc"


def create_isolated_e2e_project(client: TestClient) -> dict:
    """Create the smallest real project accepted by the public API."""
    cantons = client.get(
        "/api/v1/locations/cantons", params={"province": "Azuay"}
    )
    assert cantons.status_code == 200, cantons.text
    cuenca = next(
        canton for canton in cantons.json() if canton["name"] == "Cuenca"
    )

    response = client.post(
        "/api/v1/projects",
        json={
            "name": "Obra aislada E2E - archivos",
            "description": "Fixture de soporte para la boveda documental",
            "canton_id": cuenca["id"],
            "currency": "USD",
            "base_date": date(2026, 8, 10).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def vault_client(client: TestClient, tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path / "vault")
    client.app.dependency_overrides[get_document_storage] = lambda: storage
    yield client
    client.app.dependency_overrides.pop(get_document_storage, None)


def test_e2e_fixtures_and_public_api_support_document_flow(vault_client: TestClient):
    pdf_bytes = PDF_FIXTURE.read_bytes()
    ifc_bytes = IFC_FIXTURE.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    assert ifc_bytes.startswith(b"ISO-10303-21;")
    assert ifc_bytes.rstrip().endswith(b"END-ISO-10303-21;")
    assert pdf_bytes != ifc_bytes

    project = create_isolated_e2e_project(vault_client)
    listed = vault_client.get("/api/v1/projects")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [project["id"]]

    categories_response = vault_client.get(
        f"/api/v1/projects/{project['id']}/documents/categories"
    )
    assert categories_response.status_code == 200
    categories = {item["key"]: item for item in categories_response.json()}
    cad = categories["cad"]

    design_response = vault_client.post(
        f"/api/v1/projects/{project['id']}/documents/folders",
        json={"category_id": cad["id"], "name": "Diseño"},
    )
    assert design_response.status_code == 201, design_response.text
    deliverables_response = vault_client.post(
        f"/api/v1/projects/{project['id']}/documents/folders",
        json={
            "category_id": cad["id"],
            "parent_id": design_response.json()["id"],
            "name": "Entregables",
        },
    )
    assert deliverables_response.status_code == 201, deliverables_response.text
    folder_id = deliverables_response.json()["id"]

    uploaded = {}
    for fixture, media_type in (
        (PDF_FIXTURE, "application/pdf"),
        (IFC_FIXTURE, "application/octet-stream"),
    ):
        response = vault_client.post(
            f"/api/v1/projects/{project['id']}/documents/upload",
            data={"category_id": cad["id"], "folder_id": folder_id},
            files={
                "file": (fixture.name, fixture.read_bytes(), media_type),
            },
        )
        assert response.status_code == 201, response.text
        uploaded[fixture.suffix] = response.json()

    pdf = uploaded[".pdf"]
    pdf_preview = vault_client.get(
        f"/api/v1/projects/{project['id']}/documents/documents/"
        f"{pdf['document']['id']}/revisions/{pdf['revision']['id']}/preview"
    )
    assert pdf_preview.status_code == 200
    assert pdf_preview.headers["content-type"].startswith("application/pdf")
    assert pdf_preview.content == pdf_bytes

    revised_pdf_bytes = pdf_bytes + b"\n% E2E revision 2\n"
    revision_response = vault_client.post(
        f"/api/v1/projects/{project['id']}/documents/upload",
        data={"category_id": cad["id"], "folder_id": folder_id},
        files={
            "file": (PDF_FIXTURE.name, revised_pdf_bytes, "application/pdf"),
        },
    )
    assert revision_response.status_code == 201, revision_response.text
    revised_pdf = revision_response.json()
    assert revised_pdf["document"]["id"] == pdf["document"]["id"]
    assert revised_pdf["revision"]["revision_number"] == 2

    original_pdf_download = vault_client.get(
        f"/api/v1/projects/{project['id']}/documents/documents/"
        f"{pdf['document']['id']}/revisions/{pdf['revision']['id']}/download"
    )
    assert original_pdf_download.status_code == 200
    assert original_pdf_download.content == pdf_bytes

    ifc = uploaded[".ifc"]
    ifc_preview = vault_client.get(
        f"/api/v1/projects/{project['id']}/documents/documents/"
        f"{ifc['document']['id']}/revisions/{ifc['revision']['id']}/preview"
    )
    assert ifc_preview.status_code == 415
    assert ifc_preview.json()["error"]["code"] == "DOCUMENT_PREVIEW_UNAVAILABLE"

    ifc_download = vault_client.get(
        f"/api/v1/projects/{project['id']}/documents/documents/"
        f"{ifc['document']['id']}/download"
    )
    assert ifc_download.status_code == 200
    assert ifc_download.content == ifc_bytes
