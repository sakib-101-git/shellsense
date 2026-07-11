import httpx
import groq
import pytest

from shellsense.providers.base import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
)
from shellsense.providers.groq_provider import GroqProvider

_REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def _response(status_code: int) -> httpx.Response:
    return httpx.Response(status_code, request=_REQUEST)


class _FakeCompletions:
    def __init__(self, result=None, raises=None):
        self.result = result
        self.raises = raises
        self.received_kwargs = None

    def create(self, **kwargs):
        self.received_kwargs = kwargs
        if self.raises:
            raise self.raises
        return self.result


class _FakeChat:
    def __init__(self, completions):
        self.completions = completions


def _wire_fake_client(monkeypatch, completions: _FakeCompletions):
    class _FakeGroqClient:
        def __init__(self, api_key):
            self.chat = _FakeChat(completions)

    monkeypatch.setattr("shellsense.providers.groq_provider.groq.Groq", _FakeGroqClient)


def test_missing_api_key_raises_provider_auth_error():
    with pytest.raises(ProviderAuthError):
        GroqProvider(api_key=None)


def test_explain_returns_message_content(monkeypatch):
    completion = type(
        "Completion", (), {"choices": [type("Choice", (), {"message": type("Msg", (), {"content": "  it's a typo  "})()})()]}
    )()
    fake = _FakeCompletions(result=completion)
    _wire_fake_client(monkeypatch, fake)

    provider = GroqProvider(api_key="fake-key")
    assert provider.explain("why did this fail?") == "it's a typo"
    assert fake.received_kwargs["model"] == "llama-3.1-8b-instant"
    assert fake.received_kwargs["messages"][0]["content"] == "why did this fail?"


def test_explain_maps_authentication_error(monkeypatch):
    fake = _FakeCompletions(raises=groq.AuthenticationError("bad key", response=_response(401), body=None))
    _wire_fake_client(monkeypatch, fake)

    with pytest.raises(ProviderAuthError):
        GroqProvider(api_key="fake-key").explain("x")


def test_explain_maps_rate_limit_error(monkeypatch):
    fake = _FakeCompletions(raises=groq.RateLimitError("slow down", response=_response(429), body=None))
    _wire_fake_client(monkeypatch, fake)

    with pytest.raises(ProviderRateLimitError):
        GroqProvider(api_key="fake-key").explain("x")


def test_explain_maps_connection_error(monkeypatch):
    fake = _FakeCompletions(raises=groq.APIConnectionError(request=_REQUEST))
    _wire_fake_client(monkeypatch, fake)

    with pytest.raises(ProviderConnectionError):
        GroqProvider(api_key="fake-key").explain("x")


def test_explain_maps_other_groq_errors_to_provider_error(monkeypatch):
    fake = _FakeCompletions(raises=groq.BadRequestError("bad request", response=_response(400), body=None))
    _wire_fake_client(monkeypatch, fake)

    with pytest.raises(ProviderError):
        GroqProvider(api_key="fake-key").explain("x")
