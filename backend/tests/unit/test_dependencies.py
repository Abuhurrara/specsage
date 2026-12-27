import ast
import re
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

BACKEND = Path(__file__).parents[2]
PART_OF_FASTAPI = {"starlette"}


def test_every_import_is_a_declared_production_dependency():
    """A package that is only installed for development would be missing in the image."""
    project = tomllib.loads((BACKEND / "pyproject.toml").read_text())["project"]
    declared = {
        re.split(r"[\[<>=]", dependency)[0].lower().replace("_", "-").replace(".", "-")
        for dependency in project["dependencies"]
    }
    distributions = packages_distributions()
    missing = {}
    for path in (BACKEND / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                if top == "app" or top in sys.stdlib_module_names or top in PART_OF_FASTAPI:
                    continue
                packages = {
                    p.lower().replace("_", "-").replace(".", "-") for p in distributions[top]
                }
                if not packages & declared:
                    missing[top] = path.name
    assert missing == {}
