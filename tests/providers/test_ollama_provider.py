import requests
import pytest

from shellsense.providers.base import ProviderConnectionError, ProviderError
from shellsense.providers.ollama_provider import OllamaProvider


class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        return self._json_data


def test_explain_returns_response_text(monkeypatch):
    def fake_post(url, json, timeout):
        assert url == "http://localhost:11434/api/generate"
        assert json["model"] == "qwen2.5:1.5b"
        assert json["stream"] is False
        return _FakeResponse(200, {"response": "  pip needs a virtualenv  "})

    monkeypatch.setattr("shellsense.providers.ollama_provider.requests.post", fake_post)

    provider = OllamaProvider()
    assert provider.explain("why did pip fail?") == "pip needs a virtualenv"


def test_explain_raises_connection_error_when_ollama_not_running(monkeypatch):
    def fake_post(*args, **kwargs):
        raise requests.exceptions.ConnectionError("refused")

    monkeypatch.setattr("shellsense.providers.ollama_provider.requests.post", fake_post)

    with pytest.raises(ProviderConnectionError):
        OllamaProvider().explain("x")


def test_explain_raises_connection_error_on_timeout(monkeypatch):
    def fake_post(*args, **kwargs):
        raise requests.exceptions.Timeout("slow")

    monkeypatch.setattr("shellsense.providers.ollama_provider.requests.post", fake_post)

    with pytest.raises(ProviderConnectionError):
        OllamaProvider().explain("x")


def test_explain_raises_provider_error_when_model_not_pulled(monkeypatch):
    monkeypatch.setattr(
        "shellsense.providers.ollama_provider.requests.post",
        lambda *a, **k: _FakeResponse(404, text="model not found"),
    )

    with pytest.raises(ProviderError, match="ollama pull"):
        OllamaProvider(model="does-not-exist").explain("x")


def test_explain_raises_provider_error_on_other_http_failures(monkeypatch):
    monkeypatch.setattr(
        "shellsense.providers.ollama_provider.requests.post",
        lambda *a, **k: _FakeResponse(500, text="internal error"),
    )

    with pytest.raises(ProviderError):
        OllamaProvider().explain("x")
