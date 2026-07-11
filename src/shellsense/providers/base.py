"""
Abstract interface that every generation provider must implement.

Responsibilities:
- Define `explain(prompt: str) -> str` as the single contract providers must satisfy.
- Define typed exceptions (e.g. connectivity, auth, rate-limit) so callers like the `auto`
  fallback logic can distinguish failure modes without depending on provider internals.

Adding a new provider must only ever require a new file in this package -- never changes
elsewhere (see CLAUDE.md Hard Constraints).

Implemented in Stage 7.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class ProviderError(Exception):
    """Base class for all generation-provider failures."""


class ProviderConnectionError(ProviderError):
    """The provider couldn't be reached at all (no internet, or a local server is down)."""


class ProviderAuthError(ProviderError):
    """The provider rejected the request due to a missing or invalid API key."""


class ProviderRateLimitError(ProviderError):
    """The provider rejected the request because a rate limit was exceeded."""


class Provider(ABC):
    """Every generation backend (Ollama, Groq, ...) implements this interface."""

    @abstractmethod
    def explain(self, prompt: str) -> str:
        """Send `prompt` to the underlying model and return its plain-text response.

        Raises one of the ProviderError subclasses above on failure, so fallback logic
        (try online, catch connectivity/auth/rate-limit, fall back to offline) can react
        to *why* a provider failed without knowing anything about that provider's SDK.
        """
        raise NotImplementedError
