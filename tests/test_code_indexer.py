"""Smoke test for shellsense.code_indexer — real coverage lands in Stage 5."""

import shellsense.code_indexer


def test_module_imports():
    assert shellsense.code_indexer is not None
