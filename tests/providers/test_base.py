"""Smoke test for shellsense.providers.base — real coverage lands in Stage 7."""

import shellsense.providers.base


def test_module_imports():
    assert shellsense.providers.base is not None
