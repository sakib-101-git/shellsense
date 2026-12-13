"""
Online generation provider using Groq's free-tier API.

Responsibilities:
- Implement `explain(prompt: str) -> str` by calling the Groq chat completions API.
- Default model: openai/gpt-oss-20b. (The original default, llama-3.1-8b-instant, was
  shut down on Groq's free tier on 2026-08-16; see https://console.groq.com/docs/deprecations.)
  Override with `shellsense config --groq-model <id>`.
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

DEFAULT_MODEL = "openai/gpt-oss-20b"

# Explanations are 3-5 sentences, so cap the output well below the model's limit.
MAX_COMPLETION_TOKENS = 1024


def _model_kwargs(model: str) -> dict:
    """Extra request parameters for model families that need them.

    gpt-oss models are reasoning models: low effort keeps the terminal snappy, and
    include_reasoning=False keeps the chain of thought out of the response entirely.
    Other models reject these parameters, so they're only sent to gpt-oss.
    """
    if model.startswith("openai/gpt-oss"):
        return {"reasoning_effort": "low", "include_reasoning": False}
    return {}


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
                max_completion_tokens=MAX_COMPLETION_TOKENS,
                **_model_kwargs(self.model),
            )
        except groq.AuthenticationError as exc:
            raise ProviderAuthError(f"Groq rejected the configured API key: {exc}") from exc
        except groq.RateLimitError as exc:
            raise ProviderRateLimitError(f"Groq rate limit exceeded: {exc}") from exc
        except (groq.APIConnectionError, groq.APITimeoutError) as exc:
            raise ProviderConnectionError(f"Couldn't reach Groq: {exc}") from exc
        except (groq.NotFoundError, groq.BadRequestError) as exc:
            if isinstance(exc, groq.NotFoundError) or "decommissioned" in str(exc):
                raise ProviderError(
                    f"Groq model '{self.model}' isn't available (it may have been retired). "
                    "Pick a current one from https://console.groq.com/docs/models and run "
                    "`shellsense config --groq-model <id>`."
                ) from exc
            raise ProviderError(f"Groq request failed: {exc}") from exc
        except groq.GroqError as exc:
            raise ProviderError(f"Groq request failed: {exc}") from exc

        text = (completion.choices[0].message.content or "").strip()
        if not text:
            raise ProviderError(f"Groq model '{self.model}' returned an empty response.")
        return text
