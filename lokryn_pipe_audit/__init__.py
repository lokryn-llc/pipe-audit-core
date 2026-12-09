"""Deprecated: ``lokryn-pipe-audit`` is now a thin alias for ``pipe-audit``.

Install ``pipe-audit`` and ``import pipe_audit`` instead. This package
re-exports ``pipe_audit`` so existing imports keep resolving, and warns on
import. The 0.1.x pure-Python API (connectors, drivers, ``validate_data``,
``validate_dataframe``) was replaced by the Rust engine; see the README for
the mapping. Pin ``lokryn-pipe-audit<0.2`` to keep the old API.
"""

from __future__ import annotations

import warnings
from typing import Any

import pipe_audit
from pipe_audit import *  # noqa: F401,F403
from pipe_audit import __all__  # noqa: F401

__version__ = "0.2.0"

warnings.warn(
    "lokryn-pipe-audit is deprecated: install 'pipe-audit' and 'import pipe_audit' instead.",
    DeprecationWarning,
    stacklevel=2,
)

# Old 0.1.x names and where their replacement lives in pipe_audit.
_MOVED = {
    "validate_data": "validate_bytes(data, extension, contract_toml)",
    "validate_dataframe": "validate(df, contract_toml)",
    "run_contract_validation": "run(contract)",
    "execute_validation": "run(contract)",
    "load_contract": "check_contract(toml_text) to check, then pass the TOML text",
    "check": "check_contract(toml_text)",
}


def __getattr__(name: str) -> Any:
    if name in _MOVED:
        raise AttributeError(
            f"lokryn_pipe_audit.{name} was removed in 0.2.0; use pipe_audit.{_MOVED[name]}. "
            "Pin lokryn-pipe-audit<0.2 to keep the old API."
        )
    if hasattr(pipe_audit, name):
        return getattr(pipe_audit, name)
    raise AttributeError(f"module 'lokryn_pipe_audit' has no attribute {name!r}")
