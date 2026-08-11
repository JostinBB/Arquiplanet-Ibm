from pathlib import Path


def test_frontend_healthcheck_uses_the_ipv4_listener() -> None:
    compose = (Path(__file__).parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert '"http://127.0.0.1:8080/"' in compose


def test_demo_ports_are_bound_only_to_localhost() -> None:
    compose = (Path(__file__).parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert '"127.0.0.1:${BACKEND_PORT:-8000}:8000"' in compose
    assert '"127.0.0.1:${FRONTEND_PORT:-5173}:8080"' in compose


def test_backend_startup_migrates_and_loads_local_system_catalogs() -> None:
    root = Path(__file__).parents[2]
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")

    assert "SEED_DEMO: ${SEED_DEMO:-true}" in compose
    assert (
        "alembic upgrade head && python -m app.documents.reconcile "
        "&& python -m app.core.seed"
    ) in dockerfile
    assert (root / "backend" / "app" / "locations" / "data" / "dpa_2026.csv").is_file()
