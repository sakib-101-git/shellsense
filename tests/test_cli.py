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


@pytest.fixture(autouse=True)
def no_real_retrieval(monkeypatch):
    # cli orchestrates retrieve() + provider.explain(); retrieval and provider behavior
    # each have their own dedicated test suites, so keep these tests focused on wiring.
    monkeypatch.setattr(cli, "retrieve", lambda context, **kwargs: [])


def test_capture_persists_and_prints_explanation(monkeypatch, capsys):
    fake = _FakeProvider(response="pip needs a virtualenv")
    monkeypatch.setattr(cli, "_resolve_provider", lambda: fake)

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
    monkeypatch.setattr(cli, "_resolve_provider", lambda: fake)
    cli._save_last_failure(FailureContext(command="ls /nope", exit_code=2, cwd="/tmp", stderr="No such file"))

    parser = cli._build_parser()
    args = parser.parse_args([])
    args.func(args)

    assert "explained from disk" in capsys.readouterr().out
    assert "ls /nope" in fake.received_prompt


def test_capture_prints_friendly_message_on_provider_error(monkeypatch, capsys):
    fake = _FakeProvider(raises=ProviderError("Ollama not running"))
    monkeypatch.setattr(cli, "_resolve_provider", lambda: fake)

    parser = cli._build_parser()
    args = parser.parse_args(
        ["capture", "--command", "ls /nope", "--exit-code", "1", "--cwd", "/tmp"]
    )
    args.func(args)

    err = capsys.readouterr().err
    assert "couldn't generate an explanation" in err
    assert "Ollama not running" in err


def test_index_command_reports_chunk_count(tmp_path, capsys):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")

    parser = cli._build_parser()
    args = parser.parse_args(["index", str(tmp_path)])
    args.func(args)

    assert "indexed" in capsys.readouterr().out
