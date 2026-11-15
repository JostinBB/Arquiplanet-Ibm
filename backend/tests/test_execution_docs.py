from pathlib import Path

import pytest


def test_readme_documents_execution_and_analytics_contracts():
    readme_path = Path(__file__).parents[2] / "README.md"
    if not readme_path.exists():
        pytest.skip("the production backend image intentionally excludes repository docs")
    readme = readme_path.read_text(encoding="utf-8")
    required = [
        "daily_reports",
        "daily_activity_entries",
        "execution_cost_entries",
        "Planificar → Ejecutar → Medir → Aprender",
        "SPI=",
        "CPI=",
        "Curva S",
        "No es un valor cero",
        "```mermaid",
    ]
    for marker in required:
        assert marker in readme, f"README must document {marker}"
