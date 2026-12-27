"""The academy's shared library (``academy/lib/academy_common``) for the registry core: the
few readers both the registry and the plugins' scripts use (the ``items:`` line of a review
record, #195), so that there is one of each."""
from __future__ import annotations

import sys
from pathlib import Path

_LIB = str(Path(__file__).resolve().parents[2] / "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

import academy_common as ac  # noqa: E402,F401
