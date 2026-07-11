import json

import pytest

import shellsense.cli as cli
from shellsense.context import FailureContext
from shellsense.providers.base import Provider, ProviderError


class _FakeProvider(Provider):
    def __init__(self, response="a fake explanation", raises=None):
        self.response = response
        self.raises = raises
        self.received_prompt = None

    def explain(self, prompt: str) -> str:
        self.received_prompt = prompt
        if self.raises:
            raise self.raises
        return self.response


@pytest.fixture(autouse=True)
def isolated_last_failure_path(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "LAST_FAILURE_PATH", tmp_path / "last_failure.json")
    monkeypatch.setattr(cli, "CONFIG_PATH", tmp_path / "config.toml")
    monkeypatch.setattr(cli, "CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def no_real_retrieval(monkeypatch):
    # cli orchestrates retrieve() + provider.explain(); retrieval and provider behavior
    # each have their own dedicated test suites, so keep these tests focused on wiring.
    monkeypatch.setattr(cli, "retrieve", lambda context, **kwargs: [])


def test_capture_persists_and_prints_explanation(monkeypatch, capsys):
    fake = _FakeProvider(response="pip needs a virtualenv")
    monkeypatch.setattr(cli, "_build_providers", lambda mode="auto": [fake])

    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "pip install foo", "--exit-code", "1", "--cwd", "/tmp"]
    )
    args.func(args)

    assert "pip needs a virtualenv" in capsys.readouterr().out
    assert cli.LAST_FAILURE_PATH.exists()

    saved = json.loads(cli.LAST_FAILURE_PATH.read_text())
    assert saved["command"] == "pip install foo"
    assert saved["exit_code"] == 1


def test_explain_last_with_no_prior_capture_prints_hint(capsys):
    parser = cli._build_parser()
    args = parser.parse_args([])
    args.func(args)

    assert "no failure captured" in capsys.readouterr().err


def test_explain_last_reuses_persisted_context(monkeypatch, capsys):
    fake = _FakeProvider(response="explained from disk")
    monkeypatch.setattr(cli, "_build_providers", lambda mode="auto": [fake])
    cli._save_last_failure(FailureContext(command="ls /nope", exit_code=2, cwd="/tmp", stderr="No such file"))

    parser = cli._build_parser()
    args = parser.parse_args([])
    args.func(args)

    assert "explained from disk" in capsys.readouterr().out
    assert "ls /nope" in fake.received_prompt


def test_capture_prints_friendly_message_when_all_providers_fail(monkeypatch, capsys):
    fake = _FakeProvider(raises=ProviderError("Ollama not running"))
    monkeypatch.setattr(cli, "_build_providers", lambda mode="auto": [fake])

    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "ls /nope", "--exit-code", "1", "--cwd", "/tmp"]
    )
    args.func(args)

    err = capsys.readouterr().err
    assert "couldn't generate an explanation" in err
    assert "Ollama not running" in err


def test_explain_falls_back_to_next_provider_on_error(monkeypatch, capsys):
    failing = _FakeProvider(raises=ProviderError("Groq: no API key"))
    working = _FakeProvider(response="offline explanation")
    monkeypatch.setattr(cli, "_build_providers", lambda mode="auto": [failing, working])

    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "ls /nope", "--exit-code", "1", "--cwd", "/tmp"]
    )
    args.func(args)

    assert "offline explanation" in capsys.readouterr().out


def test_build_providers_prefers_groq_when_key_configured(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "CONFIG_PATH", tmp_path / "config.toml")
    cli.CONFIG_PATH.write_text('groq_api_key = "fake-key"\n', encoding="utf-8")

    providers = cli._build_providers()

    assert type(providers[0]).__name__ == "GroqProvider"
    assert type(providers[-1]).__name__ == "OllamaProvider"


def test_build_providers_is_ollama_only_without_a_key(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "CONFIG_PATH", tmp_path / "config.toml")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    providers = cli._build_providers()

    assert len(providers) == 1
    assert type(providers[0]).__name__ == "OllamaProvider"


def test_index_command_reports_chunk_count(tmp_path, capsys):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")

    parser = cli._build_parser()
    args = parser.parse_args(["index", str(tmp_path)])
    args.func(args)

    assert "indexed" in capsys.readouterr().out


def test_offline_mode_returns_ollama_only():
    providers = cli._build_providers(mode="offline")
    assert len(providers) == 1
    assert type(providers[0]).__name__ == "OllamaProvider"


def test_online_mode_without_key_raises_provider_auth_error():
    with pytest.raises(cli.ProviderAuthError):
        cli._build_providers(mode="online")


def test_capture_with_online_mode_and_no_key_prints_single_friendly_message(monkeypatch, capsys):
    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "ls /nope", "--exit-code", "1", "--cwd", "/tmp", "--mode", "online"]
    )
    args.func(args)

    err = capsys.readouterr().err
    assert "No Groq API key configured" in err


def test_repeated_identical_failure_is_served_from_cache(monkeypatch, capsys):
    calls = []

    class _CountingProvider(Provider):
        def explain(self, prompt: str) -> str:
            calls.append(prompt)
            return "cached answer"

    monkeypatch.setattr(cli, "_build_providers", lambda mode="auto": [_CountingProvider()])

    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "pip install foo", "--exit-code", "1", "--cwd", "/tmp"]
    )
    args.func(args)
    args.func(args)

    outputs = [line for line in capsys.readouterr().out.splitlines() if line == "cached answer"]
    assert len(outputs) == 2
    assert len(calls) == 1, "provider should only be called once; the second explain should hit the cache"


def test_config_show_redacts_api_key(capsys):
    parser = cli._build_parser()
    save_args = parser.parse_args(["config", "--api-key", "sk-verysecret1234"])
    save_args.func(save_args)
    capsys.readouterr()

    show_args = parser.parse_args(["config", "--show"])
    show_args.func(show_args)
    out = capsys.readouterr().out

    assert "sk-verysecret1234" not in out
    assert "1234" in out


def test_config_writes_toml_file():
    parser = cli._build_parser()
    args = parser.parse_args(["config", "--api-key", "sk-abc", "--groq-model", "llama-3.3-70b-versatile"])
    args.func(args)

    saved = cli._load_config()
    assert saved["groq_api_key"] == "sk-abc"
    assert saved["groq_model"] == "llama-3.3-70b-versatile"
