"""
Online generation provider using Groq's free-tier API.

Responsibilities:
- Implement `explain(prompt: str) -> str` by calling the Groq chat completions API.
- Default model: llama-3.1-8b-instant (see CLAUDE.md Model & Provider Defaults table).
- Requires a user-supplied, free API key stored in ~/.shellsense/config.toml.

Implemented in Stage 9.
"""

from __future__ import annotations

import groq

from shellsense.providers.base import (
    Provider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
)

DEFAULT_MODEL = "llama-3.1-8b-instant"


class GroqProvider(Provider):
    def __init__(self, api_key: str | None, model: str = DEFAULT_MODEL) -> None:
        if not api_key:
            raise ProviderAuthError(
                "No Groq API key configured. Run `shellsense config --api-key <key>` "
                "(free key: https://console.groq.com/keys), or use offline mode instead."
            )
        self.model = model
        self._client = groq.Groq(api_key=api_key)

    def explain(self, prompt: str) -> str:
        try:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
            )
        except groq.AuthenticationError as exc:
            raise ProviderAuthError(f"Groq rejected the configured API key: {exc}") from exc
        except groq.RateLimitError as exc:
            raise ProviderRateLimitError(f"Groq rate limit exceeded: {exc}") from exc
        except (groq.APIConnectionError, groq.APITimeoutError) as exc:
            raise ProviderConnectionError(f"Couldn't reach Groq: {exc}") from exc
        except groq.GroqError as exc:
            raise ProviderError(f"Groq request failed: {exc}") from exc

        return (completion.choices[0].message.content or "").strip()
