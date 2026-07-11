"""Smoke test for shellsense.providers.groq_provider — real coverage lands in Stage 9."""

import shellsense.providers.groq_provider


def test_module_imports():
    assert shellsense.providers.groq_provider is not None
