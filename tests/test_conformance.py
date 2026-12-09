"""Run the shared contract spec v1 conformance suite.

The cases in ``tests/spec_v1/conformance`` are copied from the Rust CLI
(``pipa-core/spec/v1/conformance``); both implementations must agree on
every one. ``expected.json`` is either ``{"errors": [...]}``, checked
against the spec checker, or ``{"results": [...]}``, checked against the
validation engine on ``data.csv``.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from lokryn_pipe_audit.contracts import parse_contract_data
from lokryn_pipe_audit.drivers import get_driver
from lokryn_pipe_audit.engine import validate_dataframe
from lokryn_pipe_audit.errors import ContractParseError
from lokryn_pipe_audit.spec import check, json_schema

ROOT = Path(__file__).parent / "spec_v1" / "conformance"
CASES = sorted(p for p in ROOT.iterdir() if p.is_dir())


def test_suite_is_present():
    assert len(CASES) >= 25


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_case(case: Path):
    doc = tomllib.loads((case / "contract.toml").read_text(encoding="utf-8"))
    expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
    assert set(expected) <= {"errors", "results"}

    if "errors" in expected:
        got = [
            {
                "code": e.code,
                "path": e.path,
                **({"suggestion": e.suggestion} if e.suggestion else {}),
            }
            for e in check(doc)
        ]
        assert got == expected["errors"]
        if expected["errors"]:
            with pytest.raises(ContractParseError):
                parse_contract_data(doc)
        else:
            parse_contract_data(doc)

    if "results" in expected:
        contracts = parse_contract_data(doc)
        df = get_driver("csv").load((case / "data.csv").read_bytes())
        got = [
            {"column": r.column, "rule": r.rule, "result": r.result}
            for r in validate_dataframe(df, contracts)
        ]
        assert got == expected["results"]


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_json_schema_agrees_with_checker(case: Path):
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(json_schema())
    doc = tomllib.loads((case / "contract.toml").read_text(encoding="utf-8"))
    expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
    # JSON Schema cannot say "max >= min", so inverted_bounds is valid to it.
    valid = expected.get("errors") == [] or "results" in expected or case.name == "inverted_bounds"
    assert validator.is_valid(doc) == valid
