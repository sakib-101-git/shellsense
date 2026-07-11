"""Smoke test for shellsense.cli — real coverage lands in Stage 10."""

import shellsense.cli


def test_module_imports():
    assert shellsense.cli is not None
