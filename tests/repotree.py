"""The repository's files, listed the same way by every test that polices the tree."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".ruff_cache", ".mypy_cache", ".pytest_cache", ".claude"}
SKIP_DIRS |= {"build"}


def tree_files() -> list[Path]:
    """Every file under the repository root, outside tool caches and virtual environments."""
    found = [p for p in ROOT.rglob("*") if p.is_file()]
    return sorted(
        p
        for p in found
        if not any(part in SKIP_DIRS or part.endswith(".egg-info") for part in p.relative_to(ROOT).parts)
    )
