import pytest

from shellsense.providers.base import (
    Provider,
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
)


def test_provider_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        Provider()


def test_subclass_without_explain_cannot_be_instantiated():
    class Incomplete(Provider):
        pass

    with pytest.raises(TypeError):
        Incomplete()


def test_subclass_implementing_explain_can_be_instantiated():
    class Complete(Provider):
        def explain(self, prompt: str) -> str:
            return "ok"

    assert Complete().explain("x") == "ok"


@pytest.mark.parametrize(
    "exc_cls", [ProviderConnectionError, ProviderAuthError, ProviderRateLimitError]
)
def test_typed_exceptions_are_provider_errors(exc_cls):
    assert issubclass(exc_cls, ProviderError)
