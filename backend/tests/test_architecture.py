import ast
from pathlib import Path


def test_budget_router_does_not_orchestrate_other_domain_models() -> None:
    router_path = Path(__file__).parents[1] / "app" / "budgets" / "router.py"
    tree = ast.parse(router_path.read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert imported_modules.isdisjoint(
        {
            "app.apus.models",
            "app.projects.models",
            "app.resources.models",
        }
    )
