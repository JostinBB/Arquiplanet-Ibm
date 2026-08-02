from pathlib import Path


def test_frontend_healthcheck_uses_the_ipv4_listener() -> None:
    compose = (Path(__file__).parents[2] / "docker-compose.yml").read_text(encoding="utf-8")

    assert '"http://127.0.0.1:8080/"' in compose
