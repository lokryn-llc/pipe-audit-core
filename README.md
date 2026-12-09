# lokryn-pipe-audit

Pipe Audit for Python, built on Polars. Define data contracts in a few lines
of TOML, validate files from local disk, S3, GCS or Azure Blob Storage, and
route each file to a destination when it passes or to quarantine when it
fails. Every step is written to a JSONL audit log, and each routed file is
recorded with its location, size and SHA-256.

Contracts use the same TOML format as the [`pipa` CLI](https://github.com/lokryn-llc/pipe-audit),
and the shared rules are tested for identical results in both. Sealing logs
into a verifiable ledger (`pipa logs verify`) is currently CLI-only.

## Installation

```bash
pip install lokryn-pipe-audit
```

## Quick Start

```python
from pathlib import Path

from lokryn_pipe_audit import get_driver, load_contract, validate_dataframe

# Load a validation contract
contract = load_contract("contracts/users.toml")

# Load data with the appropriate driver
driver = get_driver("csv")
df = driver.load(Path("users.csv").read_bytes())

# Validate
results = validate_dataframe(df, contract)
failures = [result for result in results if result.result == "fail"]
skipped = [result for result in results if result.result == "skipped"]

if not failures and not skipped and results:
    print("Validation passed!")
else:
    for result in failures + skipped:
        print(f"{result.result}: {result.rule} on {result.column}: {result.details}")
    if not results:
        print("No validation checks were run.")
```

`validate_dataframe` returns a list of rule results. The async `validate_data`
function returns a `ValidationOutcome`; its `passed` field means no rules failed,
so also inspect `skip_count` and `results` when requiring every check to run.

## Contracts

Define validation rules in TOML:

```toml
[contract]
name = "users"
version = "1.0"

[[columns]]
name = "email"
validation = [
    { rule = "not_null" },
    { rule = "unique" },
    { rule = "pattern", pattern = "^[\\w.-]+@[\\w.-]+\\.\\w+$" }
]

[[columns]]
name = "age"
validation = [
    { rule = "not_null" },
    { rule = "range", min = 0, max = 150 }
]

[[columns]]
name = "status"
validation = [
    { rule = "in_set", values = ["active", "inactive", "pending"] }
]
```

## Running a contract end to end

`run_contract_validation` reads `contracts/<name>.toml` from the working
directory, fetches the `[source]`, validates it, and then routes the data:
passing data goes to `[destination]`, failing data goes to `[quarantine]`.
Leave either section out (or set `type = "not_moved"`) to skip that step.
Files are written as `<stem>_<UTC timestamp>.<ext>` in the source's format
(csv or parquet) unless `format` overrides it, with a `_quarantine` suffix
for failures. The whole file is routed (rows are not split) and the source is
left in place.

```toml
[source]
type = "local"
location = "data/users.csv"

[destination]
type = "local"          # or "s3" / "gcs" / "azure" with a profile
location = "data/validated"

[quarantine]
type = "local"
location = "data/quarantine"
```

```python
import asyncio
from lokryn_pipe_audit import Executor, JsonlLogger, run_contract_validation

outcome = asyncio.run(
    run_contract_validation(JsonlLogger(), "users", Executor.from_environment())
)
print(outcome.passed, outcome.fail_count, outcome.skip_count)
```

Contracts are checked strictly against contract spec v1 before anything
runs. A typo, an unknown rule, or a rule at the wrong level (for example
`row_count` inside a column) raises `ContractParseError` listing every
problem, with "did you mean" suggestions:

```
columns[0].validation[0].valeus: unknown parameter `valeus` (did you mean `values`?)
destinaton: unknown section `destinaton` (did you mean `destination`?)
```

`check(doc)` returns the same problems as a list, and `json_schema()` returns
a JSON Schema for editors. A rule on a column that is missing from the data
fails with ``column `x` not found``; `skipped` means a rule does not apply to
the column's type (for example `range` on a string column).

## Built-in Validators

| Validator | Description | Parameters |
|-----------|-------------|------------|
| `not_null` | No null values | - |
| `unique` | All values unique | - |
| `pattern` | Regex search anywhere in the value; anchor with `^...$` to match the whole value | `pattern` |
| `range` | Numeric range | `min`, `max` |
| `in_set` | Value in allowed set | `values` |
| `boolean` | true/false/1/0/t/f/yes/no/y/n, any case (or your own tokens) | `values` (optional) |
| `completeness` | Non-null ratio above threshold | `min_ratio` (0 to 1) |
| `mean_between` | Column mean in range | `min`, `max` |
| `row_count` | Row count in range | `min`, `max` |
| `compound_unique` | Unique across columns | `columns` |
| `date_format` | Date string format | `format` |
| `outlier_sigma` | No outliers beyond N sigma | `sigma` |

## Storage Connectors

### Local
```python
from lokryn_pipe_audit import LocalConnector

connector = LocalConnector()
data = await connector.fetch("/path/to/file.csv")
```

### S3
```python
from lokryn_pipe_audit import S3Connector, load_profiles, get_profile

profiles = load_profiles("profiles.toml")
profile = get_profile(profiles, "my_s3_profile")

connector = S3Connector.from_profile_and_url(profile, "s3://bucket/key")
data = await connector.fetch("s3://bucket/data.csv")
```

### GCS
```python
from lokryn_pipe_audit import GCSConnector, load_profiles, get_profile

profiles = load_profiles("profiles.toml")
profile = get_profile(profiles, "my_gcs_profile")

connector = GCSConnector.from_profile_and_url(profile, "gs://bucket/key")
data = await connector.fetch("gs://bucket/data.csv")
```

### Azure Blob Storage
```python
from lokryn_pipe_audit import AzureConnector, load_profiles, get_profile

profiles = load_profiles("profiles.toml")
profile = get_profile(profiles, "my_azure_profile")

url = "https://account.blob.core.windows.net/container/blob"
connector = AzureConnector.from_profile_and_url(profile, url)
data = await connector.fetch(url)
```

## Profiles

Configure storage credentials in `profiles.toml`:

```toml
[s3_profile]
provider = "s3"
region = "us-east-1"
access_key = "${AWS_ACCESS_KEY_ID}"
secret_key = "${AWS_SECRET_ACCESS_KEY}"

[gcs_profile]
provider = "gcs"
service_account_json = "${GCS_SERVICE_ACCOUNT_JSON}"

[azure_profile]
provider = "azure"
connection_string = "${AZURE_STORAGE_CONNECTION_STRING}"
```

Environment variables in `${VAR}` format are automatically expanded.

## File Formats

- CSV (`.csv`)
- Parquet (`.parquet`)

## License

MIT - See [LICENSE](LICENSE) for details.

## Links

- [Lokryn](https://lokryn.com)
- [Documentation](https://docs.lokryn.com/pipe-audit)
