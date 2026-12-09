"""Property tests: each validator against a plain-Python oracle.

Hypothesis generates columns (with nulls, duplicates, empty columns,
unicode, extreme floats) and rule parameters; every validator must agree
with a few lines of obvious Python about pass/fail and, where it reports
one, the bad count.
"""

from __future__ import annotations

import math
import re

import polars as pl
import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from lokryn_pipe_audit.validators import (
    CompletenessValidator,
    CompoundUniqueValidator,
    DistinctnessValidator,
    FileCompletenessValidator,
    InSetValidator,
    MaxLengthValidator,
    MeanBetweenValidator,
    NotInSetValidator,
    NotNullValidator,
    OutlierSigmaValidator,
    PatternValidator,
    RangeValidator,
    RowCountValidator,
    UniqueValidator,
)

settings.register_profile("default", max_examples=200, deadline=None)
settings.load_profile("default")

small_text = st.text(min_size=0, max_size=8)
maybe_text = st.one_of(st.none(), small_text)
text_cols = st.lists(maybe_text, max_size=30)
int_cols = st.lists(st.one_of(st.none(), st.integers(-10**6, 10**6)), max_size=30)
finite = st.floats(allow_nan=False, allow_infinity=False, min_value=-1e9, max_value=1e9)
float_cols = st.lists(st.one_of(st.none(), finite), max_size=30)


def str_df(values: list[str | None]) -> pl.DataFrame:
    return pl.DataFrame({"c": pl.Series(values, dtype=pl.String)})


def bad_count(details: str | None) -> int | None:
    m = re.search(r"bad_count=(\d+)", details or "")
    return int(m.group(1)) if m else None


@given(text_cols)
def test_not_null(values):
    r = NotNullValidator().validate(str_df(values), "c")
    assert (r.status == "pass") == (None not in values)


@given(st.one_of(text_cols, int_cols))
def test_unique_treats_null_as_a_value(values):
    df = pl.DataFrame({"c": values}) if values else str_df([])
    r = UniqueValidator().validate(df, "c")
    assert (r.status == "pass") == (len(set(values)) == len(values))


@given(text_cols, st.integers(0, 10))
def test_max_length_counts_characters_not_bytes(values, limit):
    r = MaxLengthValidator(limit).validate(str_df(values), "c")
    expected = sum(1 for v in values if v is not None and len(v) > limit)
    assert (r.status == "pass") == (expected == 0)
    if expected:
        assert bad_count(r.details) == expected


@given(int_cols, st.integers(-1000, 1000), st.integers(0, 2000))
def test_range_on_integers_ignores_nulls(values, lo, width):
    hi = lo + width
    df = pl.DataFrame({"c": pl.Series(values, dtype=pl.Int64)})
    r = RangeValidator(lo, hi).validate(df, "c")
    expected = sum(1 for v in values if v is not None and not lo <= v <= hi)
    assert (r.status == "pass") == (expected == 0)
    if expected:
        assert bad_count(r.details) == expected


@given(float_cols, finite, st.floats(0, 1e6))
def test_range_on_floats(values, lo, width):
    hi = lo + width
    df = pl.DataFrame({"c": pl.Series(values, dtype=pl.Float64)})
    r = RangeValidator(lo, hi).validate(df, "c")
    expected = sum(1 for v in values if v is not None and not lo <= v <= hi)
    assert (r.status == "pass") == (expected == 0)


def test_range_fails_nan():
    """NaN is not inside any range. Polars orders NaN above every number."""
    df = pl.DataFrame({"c": [1.0, float("nan")]})
    r = RangeValidator(0, 10).validate(df, "c")
    assert r.status == "fail"
    assert bad_count(r.details) == 1


@given(text_cols, st.lists(small_text, max_size=5))
def test_in_set_and_not_in_set_partition_non_null_values(values, allowed):
    df = str_df(values)
    non_null = [v for v in values if v is not None]
    outside = sum(1 for v in non_null if v not in allowed)
    inside = len(non_null) - outside
    r_in = InSetValidator(allowed).validate(df, "c")
    r_out = NotInSetValidator(allowed).validate(df, "c")
    assert (r_in.status == "pass") == (outside == 0)
    assert (r_out.status == "pass") == (inside == 0)


@given(text_cols, st.floats(0, 1))
def test_completeness(values, min_ratio):
    r = CompletenessValidator(min_ratio).validate(str_df(values), "c")
    if not values:
        assert r.status == "pass"
        return
    ratio = sum(v is not None for v in values) / len(values)
    assert (r.status == "pass") == (ratio >= min_ratio)


@given(text_cols, st.floats(0, 1))
def test_distinctness(values, min_ratio):
    r = DistinctnessValidator(min_ratio).validate(str_df(values), "c")
    if not values:
        assert r.status == "pass"
        return
    ratio = len(set(values)) / len(values)
    assert (r.status == "pass") == (ratio >= min_ratio)


@given(float_cols, finite, st.floats(0, 1e6))
def test_mean_between_ignores_nulls(values, lo, width):
    df = pl.DataFrame({"c": pl.Series(values, dtype=pl.Float64)})
    r = MeanBetweenValidator(lo, lo + width).validate(df, "c")
    present = [v for v in values if v is not None]
    if not present:
        assert r.status == "skipped"
        return
    mean = math.fsum(present) / len(present)
    # Skip values within float rounding of a bound.
    assume(abs(mean - lo) > 1e-6 and abs(mean - (lo + width)) > 1e-6)
    assert (r.status == "pass") == (lo <= mean <= lo + width)


@given(st.lists(st.integers(-1000, 1000), min_size=2, max_size=30), st.floats(0.5, 5))
def test_outlier_sigma_uses_sample_stdev(values, sigma):
    df = pl.DataFrame({"c": pl.Series(values, dtype=pl.Float64)})
    r = OutlierSigmaValidator(sigma).validate(df, "c")
    mean = sum(values) / len(values)
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
    if sd == 0:
        assert r.status == "pass"
        return
    devs = [abs(v - mean) for v in values]
    assume(all(abs(d - sigma * sd) > 1e-9 for d in devs))
    expected = sum(d > sigma * sd for d in devs)
    assert (r.status == "pass") == (expected == 0)


@given(st.lists(st.tuples(st.integers(0, 3), st.sampled_from(["a", "b", None])), max_size=30))
def test_compound_unique(rows):
    df = pl.DataFrame({"x": [r[0] for r in rows], "y": pl.Series([r[1] for r in rows], dtype=pl.String)})
    r = CompoundUniqueValidator(["x", "y"]).validate(df)
    assert (r.status == "pass") == (len(set(rows)) == len(rows))


@given(st.integers(0, 50), st.integers(0, 50), st.one_of(st.none(), st.integers(0, 50)))
def test_row_count(rows, lo, hi):
    df = pl.DataFrame({"c": list(range(rows))})
    r = RowCountValidator(lo, hi).validate(df)
    ok = rows >= lo and (hi is None or rows <= hi)
    assert (r.status == "pass") == ok


@given(st.lists(st.lists(st.one_of(st.none(), st.integers(-100, 100)), min_size=3, max_size=3), max_size=20), st.floats(0, 1))
def test_file_completeness(rows, min_ratio):
    df = pl.DataFrame({"a": [r[0] for r in rows], "b": [r[1] for r in rows], "c": [r[2] for r in rows]},
                      schema={"a": pl.Int64, "b": pl.Int64, "c": pl.Int64})
    r = FileCompletenessValidator(min_ratio).validate(df)
    if not rows:
        assert r.status == "pass"
        return
    # Spec v1: the share of rows with no null in any column.
    ratio = sum(all(v is not None for v in row) for row in rows) / len(rows)
    assert (r.status == "pass") == (ratio >= min_ratio)


@given(text_cols)
def test_pattern_nulls_never_fail(values):
    r = PatternValidator(r".*").validate(str_df(values), "c")
    assert r.status == "pass"


@pytest.mark.parametrize("dtype,values", [(pl.Int64, [1, 2]), (pl.Boolean, [True])])
def test_string_rules_skip_non_string_columns(dtype, values):
    df = pl.DataFrame({"c": pl.Series(values, dtype=dtype)})
    for v in (PatternValidator("x"), MaxLengthValidator(1), InSetValidator(["a"]), NotInSetValidator(["a"])):
        assert v.validate(df, "c").status == "skipped"


def test_numeric_rules_skip_string_columns():
    df = str_df(["1", "2"])
    for v in (RangeValidator(0, 1), MeanBetweenValidator(0, 1), OutlierSigmaValidator(3)):
        assert v.validate(df, "c").status == "skipped"
