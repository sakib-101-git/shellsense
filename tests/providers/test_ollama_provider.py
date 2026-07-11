"""Smoke test for shellsense.providers.ollama_provider — real coverage lands in Stage 7."""

import shellsense.providers.ollama_provider


def test_module_imports():
    assert shellsense.providers.ollama_provider is not None
