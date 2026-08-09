import ast
from pathlib import Path


BACKEND_ROOT = Path(__file__).parents[1]


def test_budget_router_does_not_orchestrate_other_domain_models() -> None:
    router_path = BACKEND_ROOT / "app" / "budgets" / "router.py"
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


def test_project_foundation_modules_keep_explicit_layers() -> None:
    for module in ("clients", "templates"):
        module_path = BACKEND_ROOT / "app" / module
        assert {
            "models.py",
            "schemas.py",
            "repository.py",
            "service.py",
            "router.py",
        } <= {path.name for path in module_path.iterdir()}
    assert (BACKEND_ROOT / "app" / "projects" / "dashboard.py").is_file()


def test_onboarding_has_one_commit_boundary_and_rolls_back_failures() -> None:
    tree = ast.parse(
        (BACKEND_ROOT / "app" / "projects" / "service.py").read_text(
            encoding="utf-8"
        )
    )
    onboarding = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "onboard_project"
    )
    calls = [
        node.func.attr
        for node in ast.walk(onboarding)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    ]
    assert calls.count("commit") == 1
    assert "rollback" in calls


def test_project_dashboard_composer_has_no_write_calls() -> None:
    tree = ast.parse(
        (BACKEND_ROOT / "app" / "projects" / "dashboard.py").read_text(
            encoding="utf-8"
        )
    )
    called_methods = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert called_methods.isdisjoint({"add", "delete", "commit", "flush"})
