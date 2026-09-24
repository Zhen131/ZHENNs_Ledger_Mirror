"""The code under test is this checkout's (57B S-0). The virtual environment is an editable install that points
at one working directory; a second working directory of the same repository runs its tests with
``PYTHONPATH=<that directory>/src`` in front. Forgetting it would test the other directory's code without a
word of warning: this test turns red instead. In the directory the install points at, both are the same place
and it is green there too."""

from __future__ import annotations

from pathlib import Path

import ledger_mirror

ROOT = Path(__file__).resolve().parents[1]


def test_the_package_under_test_is_this_checkouts():
    imported = Path(ledger_mirror.__file__).resolve()
    assert imported.is_relative_to(ROOT / "src"), f"ledger_mirror comes from {imported}, not from {ROOT / 'src'}: put {ROOT / 'src'} first on PYTHONPATH"
