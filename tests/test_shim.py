import importlib
import sys

import pytest


def _fresh_import():
    sys.modules.pop("lokryn_pipe_audit", None)
    return importlib.import_module("lokryn_pipe_audit")


def test_import_warns():
    with pytest.warns(DeprecationWarning, match="pipe-audit"):
        _fresh_import()


def test_reexports_pipe_audit():
    import pipe_audit

    with pytest.warns(DeprecationWarning):
        shim = _fresh_import()
    assert pipe_audit.__all__
    for name in pipe_audit.__all__:
        assert getattr(shim, name) is getattr(pipe_audit, name), name


def test_removed_names_point_to_replacement():
    with pytest.warns(DeprecationWarning):
        shim = _fresh_import()
    with pytest.raises(AttributeError, match=r"pipe_audit\.validate\(df"):
        shim.validate_dataframe  # noqa: B018
    with pytest.raises(AttributeError, match="no attribute 'nope'"):
        shim.nope  # noqa: B018


def test_works_through_the_shim():
    with pytest.warns(DeprecationWarning):
        shim = _fresh_import()
    errors = shim.check_contract('[contract]\nname = "x"\nversion = "1.0"\nspec = 1\n')
    assert isinstance(errors, list)
    assert shim.SPEC_VERSION == 1
