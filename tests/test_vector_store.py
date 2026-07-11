"""Smoke test for shellsense.vector_store — real coverage lands in Stage 3."""

import shellsense.vector_store


def test_module_imports():
    assert shellsense.vector_store is not None
