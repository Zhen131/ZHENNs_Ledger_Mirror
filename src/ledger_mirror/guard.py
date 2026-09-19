"""One safety rail: a real export must never be processed into the repository.

Real exports are named ``…-backup-….json`` by the ledger. If such a file is
given together with a data directory (or output path) that lies inside this
repository, the program refuses to run. ``samples/sample_backup.json`` does not
match the pattern and is unaffected.
"""

from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path
from typing import Iterable

REAL_EXPORT_PATTERN = "*-backup-*.json"


class RealDataInsideRepoError(RuntimeError):
    """A real export would be processed into a directory inside the repository."""


def repo_root(start: Path | None = None) -> Path | None:
    """The directory holding ``pyproject.toml`` above this package, if any."""
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return None


def looks_like_real_export(backup_path: str | Path) -> bool:
    return fnmatch(Path(backup_path).name, REAL_EXPORT_PATTERN)


def check_real_data_paths(
    backup_path: str | Path,
    targets: Iterable[str | Path | None],
    root: Path | None = None,
) -> None:
    """Raise if ``backup_path`` is a real export and any target is inside the repo."""
    if not looks_like_real_export(backup_path):
        return
    root = root if root is not None else repo_root()
    if root is None:
        return
    root = root.resolve()
    for target in targets:
        if target is None:
            continue
        resolved = Path(target).resolve()
        if resolved == root or root in resolved.parents:
            raise RealDataInsideRepoError(
                f"refusing to run: {Path(backup_path).name} looks like a real export and "
                f"{target} is inside the repository ({root}). Real data and everything derived "
                "from it go to a private directory: pass --data-dir (and --out) outside the repo."
            )
