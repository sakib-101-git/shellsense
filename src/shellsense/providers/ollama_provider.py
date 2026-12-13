"""
Offline generation provider using a local Ollama model.

Responsibilities:
- Implement `explain(prompt: str) -> str` by calling a locally running Ollama server.
- Default model: qwen2.5:1.5b (see CLAUDE.md Model & Provider Defaults table).
- Must make zero network calls outside localhost -- required to work with no internet.

Implemented in Stage 7.
"""

from __future__ import annotations

import requests

from shellsense.providers.base import Provider, ProviderConnectionError, ProviderError

DEFAULT_MODEL = "qwen2.5:1.5b"
DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_TIMEOUT_SECONDS = 60


class OllamaProvider(Provider):
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def explain(self, prompt: str) -> str:
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
                timeout=self.timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise ProviderConnectionError(
                f"Ollama at {self.base_url} timed out after {self.timeout}s."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise ProviderConnectionError(
                f"Couldn't reach Ollama at {self.base_url}. Is it running? Try `ollama serve`."
            ) from exc

        if response.status_code == 404:
            raise ProviderError(f"Model '{self.model}' isn't pulled yet. Run `ollama pull {self.model}` first.")
        if not response.ok:
            raise ProviderError(f"Ollama returned HTTP {response.status_code}: {response.text[:200]}")

        try:
            text = (response.json().get("response") or "").strip()
        except ValueError as exc:
            raise ProviderError("Ollama returned a response that isn't valid JSON.") from exc
        if not text:
            raise ProviderError(f"Ollama model '{self.model}' returned an empty response.")
        return text
