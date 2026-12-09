"""End-to-end tests for run_contract_validation, including data movement."""

from __future__ import annotations

import hashlib
from pathlib import Path

import polars as pl
import pytest

from lokryn_pipe_audit import (
    Executor,
    InMemoryLogger,
    ValidationError,
    run_contract_validation,
    validate_data,
)

EXECUTOR = Executor(user="tester", host="test-host")


def _project(tmp_path: Path, values: str, extra: str = "", rules: str = '{ rule = "unique" }') -> None:
    (tmp_path / "contracts").mkdir(exist_ok=True)
    (tmp_path / "input.csv").write_text(f"id\n{values}", encoding="utf-8")
    (tmp_path / "contracts" / "people.toml").write_text(
        f"""[contract]
name = "people"
version = "1.0"

[source]
type = "local"
location = "input.csv"

{extra}

[[columns]]
name = "id"
validation = [{rules}]
""",
        encoding="utf-8",
    )


SINKS = """
[destination]
type = "local"
location = "out/good"

[quarantine]
type = "local"
location = "out/bad"
"""


def _events(logger: InMemoryLogger) -> list[str]:
    return [e.event for e in logger.entries]


async def test_passing_data_is_written_to_destination(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _project(tmp_path, "1\n2\n3\n", SINKS)
    logger = InMemoryLogger()

    outcome = await run_contract_validation(logger, "people", EXECUTOR, profiles={})

    assert outcome.passed
    written = list((tmp_path / "out" / "good").glob("input_*.csv"))
    assert len(written) == 1
    assert written[0].read_text(encoding="utf-8").splitlines() == ["id", "1", "2", "3"]
    assert not (tmp_path / "out" / "bad").exists()
    assert "movement_success" in _events(logger)


async def test_failing_data_is_quarantined(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _project(tmp_path, "1\n1\n", SINKS)
    logger = InMemoryLogger()

    outcome = await run_contract_validation(logger, "people", EXECUTOR, profiles={})

    assert not outcome.passed
    assert outcome.fail_count == 1
    assert len(list((tmp_path / "out" / "bad").glob("input_*_quarantine.csv"))) == 1
    assert not (tmp_path / "out" / "good").exists()
    assert "movement_quarantine" in _events(logger)


async def test_no_sinks_means_no_movement(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _project(tmp_path, "1\n2\n")
    logger = InMemoryLogger()

    outcome = await run_contract_validation(logger, "people", EXECUTOR, profiles={})

    assert outcome.passed
    assert not any(e.startswith("movement_") for e in _events(logger))


async def test_missing_remote_profile_skips_movement_without_raising(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _project(
        tmp_path,
        "1\n2\n",
        '[destination]\ntype = "s3"\nlocation = "s3://bucket/out"\nprofile = "missing"\n',
    )
    logger = InMemoryLogger()

    outcome = await run_contract_validation(logger, "people", EXECUTOR, profiles={})

    assert outcome.passed
    assert "movement_skipped" in _events(logger)


async def test_misplaced_rule_is_reported_as_skipped(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _project(tmp_path, "1\n2\n", rules='{ rule = "row_count", min = 1 }')

    outcome = await run_contract_validation(InMemoryLogger(), "people", EXECUTOR, profiles={})

    assert outcome.skip_count == 1
    assert outcome.results[0].result == "skipped"
    assert "not supported at column level" in (outcome.results[0].details or "")


async def test_unknown_contract_raises(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValidationError, match="not found"):
        await run_contract_validation(InMemoryLogger(), "nope", EXECUTOR, profiles={})


async def test_validate_data_from_bytes(tmp_path):
    _project(tmp_path, "")
    outcome = await validate_data(b"id\n1\n1\n", tmp_path / "contracts" / "people.toml", EXECUTOR)
    assert not outcome.passed
    assert outcome.fail_count == 1


def _detail(details: str, key: str) -> str:
    return next(kv.split("=", 1)[1] for kv in details.split() if kv.startswith(f"{key}="))


async def test_movement_log_records_location_size_and_hash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for rows, sink_dir, event in [("1\n2\n", "good", "movement_success"), ("1\n1\n", "bad", "movement_quarantine")]:
        _project(tmp_path, rows, SINKS)
        logger = InMemoryLogger()
        await run_contract_validation(logger, "people", EXECUTOR, profiles={})
        entry = next(e for e in logger.entries if e.event == event)
        written = next((tmp_path / "out" / sink_dir).iterdir())
        data = written.read_bytes()
        assert Path(_detail(entry.details, "location")).resolve() == written.resolve()
        assert _detail(entry.details, "bytes") == str(len(data))
        assert _detail(entry.details, "sha256") == hashlib.sha256(data).hexdigest()


async def test_parquet_source_is_written_as_parquet_by_default(tmp_path, monkeypatch):
    # Regression: the filename took the source extension but the bytes
    # defaulted to CSV, producing CSV text in a `.parquet` file.
    monkeypatch.chdir(tmp_path)
    pl.DataFrame({"id": [1, 2, 3]}).write_parquet(tmp_path / "input.parquet")
    _project(tmp_path, "1\n", SINKS)
    contract = tmp_path / "contracts" / "people.toml"
    contract.write_text(contract.read_text().replace("input.csv", "input.parquet"))
    logger = InMemoryLogger()

    outcome = await run_contract_validation(logger, "people", EXECUTOR, profiles={})

    assert outcome.passed
    written = list((tmp_path / "out" / "good").glob("input_*.parquet"))
    assert len(written) == 1
    assert written[0].read_bytes()[:4] == b"PAR1"
    assert pl.read_parquet(written[0])["id"].to_list() == [1, 2, 3]
