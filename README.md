# lokryn-pipe-audit (deprecated)

This package is now an alias for [`pipe-audit`](https://github.com/lokryn-llc/pipe-audit/tree/main/python),
the Python bindings over the same Rust engine as the `pipa` CLI. Install that
instead:

```bash
pip install pipe-audit
```

```python
import pipe_audit
```

`lokryn-pipe-audit` 0.2.0 depends on `pipe-audit`, re-exports `pipe_audit`, and
warns with a `DeprecationWarning` on import. This repository is archived;
development continues in [lokryn-llc/pipe-audit](https://github.com/lokryn-llc/pipe-audit).

## Moving from 0.1.x

The 0.1.x pure-Python engine is gone. Pin `lokryn-pipe-audit<0.2` to keep it.
Otherwise:

| 0.1.x | pipe-audit |
|---|---|
| `validate_dataframe(df, load_contract(path))` | `pipe_audit.validate(df, Path(path).read_text())` |
| `await validate_data(data, path)` | `pipe_audit.validate_bytes(data, "csv", Path(path).read_text())` |
| `run_contract_validation(...)`, connectors, movement | `pipe_audit.run("contract_name")` (reads, validates, routes and logs like `pipa run`) |
| `check(toml_text)` | `pipe_audit.check_contract(toml_text)` |
| `json_schema()` | `pipe_audit.json_schema()` |

Contracts must declare `spec = 1` under `[contract]`; see the
[spec](https://github.com/lokryn-llc/pipe-audit/tree/main/pipa-core/spec/v1).

## License

MIT
