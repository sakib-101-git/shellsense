"""Smoke test for shellsense.retriever — real coverage lands in Stage 6."""

import shellsense.retriever


def test_module_imports():
    assert shellsense.retriever is not None
