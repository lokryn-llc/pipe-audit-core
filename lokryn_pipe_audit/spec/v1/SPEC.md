# Pipe Audit contract spec, version 1

This folder is the single source of truth for what a Pipe Audit contract may
say and what each rule returns. The Rust CLI (`pipa`) and the Python package
both read the same files:

| File | What it is |
|---|---|
| `rules.json` | Every section, key, rule and rule parameter, with types and bounds. Both checkers are driven by it. |
| `contract.schema.json` | JSON Schema (draft 2020-12) generated from `rules.json` (`pipa contract schema`). For editors. |
| `conformance/<case>/` | Shared test cases. Each has `contract.toml`, an optional `data.csv`, and `expected.json`. |

## Versioning

`[contract] spec = 1` declares the spec version. It is optional; a contract
without it is read as spec 1. Any other value is an `unsupported_spec`
error, so an old binary never half-understands a newer contract.

## Strictness

A contract is checked before it is used. Every problem is reported at once,
each with a stable code and a path into the document:

| Code | Meaning |
|---|---|
| `unknown_key` | A section, key or rule parameter that spec 1 does not define. Misspellings carry a suggestion. |
| `missing_key` | A required section, key, `rule` or rule parameter is absent. |
| `wrong_type` | The value has the wrong TOML type (for example a string where an integer is required). |
| `unknown_rule` | `rule = "…"` names no rule in spec 1. Misspellings carry a suggestion. |
| `rule_not_allowed_here` | A column rule under `[file]`, or a file rule under `[[columns]]`. |
| `invalid_value` | Out of bounds, not in the allowed set, or `max` below `min`. |
| `unsupported_spec` | `spec` is not 1. |

Paths look like `destination`, `contract.spec` or
`columns[0].validation[1].values`. Errors are sorted by path, then code.

A suggestion is the closest valid name within `max(2, len / 3)` edits
(Levenshtein), ties broken alphabetically.

`number` parameters accept integers and floats. `integer` parameters accept
only integers.

## Results

Validation returns one result per rule, in contract order: file rules, then
column rules, then `compound_unique`. Each result has `column`, `rule`,
`result` and optional `details`.

- `rule` is the contract name of the rule (`not_null`, `row_count`,
  `compound_unique`, …).
- `column` is the column name, `file` for file rules and `compound` for
  `compound_unique`.
- `result` is `pass`, `fail` or `skipped`. `skipped` means the rule does
  not apply to the column's type (for example `range` on a string column).

Rule semantics that both implementations must share:

- **Missing column.** Every rule on a column that is not in the data returns
  `fail` with details ``column `x` not found``. A `compound_unique` that names
  a missing column fails the same way. The run continues.
- **`exists`** passes: if the data was read, the file exists. A missing
  source is an error before validation starts.
- **File `completeness`** is the share of rows with no null in any column.
  Column `completeness` is the share of non-null values in that column.
- **`row_count`** passes when `min <= rows` and, if `max` is set,
  `rows <= max`.

## Removed in spec 1

`min_between` and `max_between` were parsed by older releases but never ran.
They are now `unknown_rule`.
