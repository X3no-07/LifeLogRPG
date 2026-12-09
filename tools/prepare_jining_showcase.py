"""Compatibility entry point; implementation lives under tools/examples/."""
from pathlib import Path as _Path
from runpy import run_path as _run_path

_exports = _run_path(str(_Path(__file__).resolve().parent / "examples" / _Path(__file__).name), run_name=__name__)
globals().update({key: value for key, value in _exports.items() if not key.startswith("__")})
