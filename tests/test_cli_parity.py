"""Parity with the Rust engine (lokryn-llc/pipe-audit-core-cli).

Both packages read the same contract TOML. These cases were run through
`pipa run` and through this package, and each test pins the result the
Rust CLI produces. Where the two disagree today the test is a strict
xfail, so whoever fixes one side has to update it deliberately.
"""

from __future__ import annotations

import polars as pl
import pytest

from lokryn_pipe_audit.contracts import parse_contract_data
from lokryn_pipe_audit.engine import validate_dataframe


def run_rule(rule: dict, values: list[str]) -> str:
    """Validate one column of CSV-like strings with one rule; return pass/fail/skipped."""
    contract = parse_contract_data(
        {
            "contract": {"name": "t", "version": "1"},
            "columns": [{"name": "c", "validation": [rule]}],
        }
    )
    # Empty strings stand in for empty CSV cells, which both CSV readers load as null.
    series = pl.Series("c", [v if v != "" else None for v in values], dtype=pl.String)
    df = pl.DataFrame([series])
    if rule["rule"] in {"range", "mean_between", "outlier_sigma", "type"}:
        df = df.with_columns(pl.col("c").cast(pl.Int64, strict=False))
    (result,) = validate_dataframe(df, contract)
    return result.result


# (case id, rule, values, result from `pipa run`)
AGREED = [
    ("pattern anchored", {"rule": "pattern", "pattern": "^abc$"}, ["abc", "xabc"], "fail"),
    ("date zero-padding optional", {"rule": "date_format", "format": "%Y-%m-%d"}, ["2024-01-05", "2024-1-5"], "pass"),
    ("date impossible day", {"rule": "date_format", "format": "%Y-%m-%d"}, ["2024-02-30"], "fail"),
    ("max_length counts chars", {"rule": "max_length", "value": 3}, ["héé", "日本語"], "pass"),
    ("max_length over", {"rule": "max_length", "value": 3}, ["abcd"], "fail"),
    ("in_set is case-sensitive", {"rule": "in_set", "values": ["a"]}, ["a", "A"], "fail"),
    ("unique counts nulls", {"rule": "unique"}, ["a", "", ""], "fail"),
    ("not_null empty cell", {"rule": "not_null"}, ["a", ""], "fail"),
    ("range", {"rule": "range", "min": 0, "max": 10}, ["1", "11", "-1"], "fail"),
    ("mean_between", {"rule": "mean_between", "min": 0.0, "max": 5.0}, ["1", "2", "9"], "pass"),
    ("outlier_sigma", {"rule": "outlier_sigma", "sigma": 1.0}, ["1", "1", "1", "1", "50"], "fail"),
    ("type int64", {"rule": "type", "dtype": "int64"}, ["1", "2"], "pass"),
    ("completeness", {"rule": "completeness", "min_ratio": 0.9}, ["a", "", "b"], "fail"),
]


@pytest.mark.parametrize("case,rule,values,rust", AGREED, ids=[c[0] for c in AGREED])
def test_matches_rust_engine(case, rule, values, rust):
    assert run_rule(rule, values) == rust


@pytest.mark.xfail(
    strict=True,
    reason="Rust uses Regex::is_match (match anywhere); Python uses re.match "
    "(anchored at the start only). Decide the semantics, then align one side.",
)
def test_pattern_matches_anywhere_like_rust():
    assert run_rule({"rule": "pattern", "pattern": "abc"}, ["abc", "xabc", "abcx"]) == "pass"


@pytest.mark.xfail(
    strict=True,
    reason="Rust accepts true/false/1/0/t/f/yes/no/y/n in any case; Python "
    "accepts only true/false/1/0 in three casings.",
)
def test_boolean_accepts_the_same_tokens_as_rust():
    assert run_rule({"rule": "boolean"}, ["true", "yes", "n", "t", "TRUE", "1"]) == "pass"
