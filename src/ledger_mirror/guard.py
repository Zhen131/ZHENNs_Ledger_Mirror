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


def _inside(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    return resolved == root or root in resolved.parents


def check_real_data_paths(
    backup_path: str | Path,
    targets: Iterable[str | Path | None],
    root: Path | None = None,
    side_files: Iterable[str | Path | None] = (),
) -> None:
    """Raise if real data would be written inside the repository.

    Real data is a backup named like a ledger export, or any side file
    (notes_sources.json, gold.json, excluded_trade_ids.json) that lives
    outside the repository. The fictional side files live in samples/;
    pytest's temporary directory is outside the repository too, so a test
    that writes side files there must also pass a data directory outside it.
    """
    root = root if root is not None else repo_root()
    if root is None:
        return
    root = root.resolve()
    reasons = []
    if looks_like_real_export(backup_path):
        reasons.append(f"{Path(backup_path).name} looks like a real export")
    for side in side_files:
        if side is not None and Path(side).exists() and not _inside(Path(side), root):
            reasons.append(f"{Path(side).name} lives outside the repository, so it is treated as real")
    if not reasons:
        return
    for target in targets:
        if target is None:
            continue
        if _inside(Path(target), root):
            raise RealDataInsideRepoError(
                f"refusing to run: {'; '.join(reasons)}, and {target} is inside the repository ({root}). "
                "Real data and everything derived from it go to a private directory: pass --data-dir "
                "(and --out / --json / --charts-dir) outside the repo."
            )
