"""Automated validation tests for all parametric build123d models in the repo."""

from __future__ import annotations

import ast
import runpy
import sys
import zipfile
from pathlib import Path
from typing import cast

import pytest
from build123d import Compound, Mesher, Part, Sketch, Solid

REPO_ROOT = Path(__file__).resolve().parent.parent

# Modules blocked by build123d-mcp's default execute_file AST sandbox
MCP_FORBIDDEN_IMPORTS = {
    "os",
    "pathlib",
    "shutil",
    "subprocess",
    "socket",
    "urllib",
    "requests",
    "ocp_vscode",
}


def discover_model_files() -> list[Path]:
    """Find every top-level <project>/model.py file in the repository."""
    return sorted(
        p
        for p in REPO_ROOT.glob("*/model.py")
        if not p.parent.name.startswith(".") and p.parent.name not in {"scripts", "tests"}
    )


MODEL_FILES = discover_model_files()


def _iter_imported_roots(source: str) -> set[str]:
    tree = ast.parse(source)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


@pytest.mark.parametrize(
    "model_path",
    MODEL_FILES,
    ids=[p.parent.name for p in MODEL_FILES],
)
def test_model_is_mcp_sandbox_safe(model_path: Path) -> None:
    """Every model.py must stay free of I/O & viewer imports so build123d-mcp can run it."""
    imported = _iter_imported_roots(model_path.read_text(encoding="utf-8"))
    forbidden = imported & MCP_FORBIDDEN_IMPORTS
    assert not forbidden, (
        f"{model_path.relative_to(REPO_ROOT)} imports modules blocked by build123d-mcp: "
        f"{sorted(forbidden)}. Keep I/O and preview logic in scripts/cad_run.py or run.py."
    )


@pytest.mark.parametrize(
    "model_path",
    MODEL_FILES,
    ids=[p.parent.name for p in MODEL_FILES],
)
def test_model_builds_valid_geometry_and_exports(model_path: Path, tmp_path: Path) -> None:
    """Every model.py must execute cleanly, produce valid solids, and export non-empty files."""
    project_dir = str(model_path.parent)
    added_path = project_dir not in sys.path
    if added_path:
        sys.path.insert(0, project_dir)
    try:
        ns = runpy.run_path(str(model_path), run_name="model")
    finally:
        if added_path and project_dir in sys.path:
            sys.path.remove(project_dir)

    raw_exports = ns.get("EXPORTS")
    assert isinstance(raw_exports, (list, tuple)) and raw_exports, (
        f"{model_path.relative_to(REPO_ROOT)} should define a non-empty EXPORTS list of parts."
    )
    parts = list(cast(list[Part | Compound | Solid | Sketch], raw_exports))

    seen_labels: set[str] = set()
    for part in parts:
        assert isinstance(part, (Part, Compound, Solid, Sketch)), (
            f"Entry {part!r} in EXPORTS is not a build123d shape."
        )
        label = part.label.strip()
        assert label, "Every part in EXPORTS must have a non-empty Part.label."
        assert label not in seen_labels, f"Duplicate Part.label {label!r} in EXPORTS."
        seen_labels.add(label)

        assert part.is_valid, f"EXPORTS part {label!r} failed BREP validity check."
        assert part.volume > 0, f"EXPORTS part {label!r} has non-positive volume."

        out_path = tmp_path / f"{label}.3mf"
        mesher = Mesher()
        mesher.add_shape(part)  # pyright: ignore[reportUnknownMemberType]
        mesher.write(out_path)  # pyright: ignore[reportUnknownMemberType]
        assert out_path.is_file() and out_path.stat().st_size > 0
        assert zipfile.is_zipfile(out_path), f"{out_path.name} is not a valid 3MF archive."
