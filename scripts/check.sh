#!/usr/bin/env bash
# Repository presubmit check suite:
#   1. JSON syntax validation
#   2. Ruff formatting check (--fix to auto-format)
#   3. Ruff linting (--fix to auto-fix safe lint rules)
#   4. Strict Pyright type checking (matches VS Code Pylance strict mode)
#   5. Pytest CAD geometry, sandbox, and export tests
#
# Usage:
#   ./scripts/check.sh          # Check only (used by git pre-commit hook)
#   ./scripts/check.sh --fix    # Auto-format & auto-fix lint issues, then verify

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

PYTHON="${VIRTUAL_ENV:-/opt/venv}/bin/python"
RUFF="${VIRTUAL_ENV:-/opt/venv}/bin/ruff"
PYRIGHT="${VIRTUAL_ENV:-/opt/venv}/bin/pyright"
PYTEST="${VIRTUAL_ENV:-/opt/venv}/bin/pytest"

FIX_MODE=0
if [[ "${1:-}" == "--fix" ]]; then
    FIX_MODE=1
fi

step() {
    printf "\n==> %s\n" "$1"
}

step "1/5 Validating JSON config files"
"${PYTHON}" - <<'EOF'
import json
from pathlib import Path

repo = Path(".")
skip = {".git", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".venv", "node_modules"}
json_files = sorted(
    p for p in repo.rglob("*.json")
    if not (skip & set(p.parts))
)
for path in json_files:
    json.loads(path.read_text(encoding="utf-8"))
print(f"Validated {len(json_files)} JSON file(s).")
EOF

if [[ "${FIX_MODE}" -eq 1 ]]; then
    step "2/5 Formatting Python files (ruff format)"
    "${RUFF}" format .
    step "3/5 Linting & auto-fixing Python files (ruff check --fix)"
    "${RUFF}" check --fix .
else
    step "2/5 Checking Python formatting (ruff format --check)"
    "${RUFF}" format --check .
    step "3/5 Linting Python files (ruff check)"
    "${RUFF}" check .
fi

step "4/5 Strict type checking (pyright)"
"${PYRIGHT}" --pythonpath "${PYTHON}"

step "5/5 Running CAD geometry & export tests (pytest)"
"${PYTEST}"

printf "\nAll checks passed!\n"
