from pathlib import Path


def test_frontend_healthcheck_uses_the_ipv4_listener() -> None:
    compose = (Path(__file__).parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert '"http://127.0.0.1:8080/"' in compose


def test_demo_ports_are_bound_only_to_localhost() -> None:
    compose = (Path(__file__).parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert '"127.0.0.1:${BACKEND_PORT:-8000}:8000"' in compose
    assert '"127.0.0.1:${FRONTEND_PORT:-5173}:8080"' in compose
