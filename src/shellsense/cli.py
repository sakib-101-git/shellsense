"""
CLI entry point for ShellSense.

Responsibilities:
- Parse command-line arguments and dispatch subcommands.
- `shellsense` (no args): explain the most recently captured shell failure.
- `shellsense capture`: internal -- invoked by hook.sh on every failed command; captures,
  persists, and immediately explains the failure.
- `shellsense index`: manually trigger code_indexer.py on the current project.
- `shellsense config`: read/write ~/.shellsense/config.toml (mode, provider, API keys).

Provider fallback implemented in Stage 9: Groq is tried first when an API key is
configured (CLAUDE.md: "groq (default), ollama (fallback)"), and any ProviderError --
no key, bad key, rate limit, no connectivity -- falls through to the local Ollama
provider, so a failure to reach Groq never leaves the user without an explanation.
Config file read/write (`shellsense config`) lands in Stage 10; for now the config file
is read if present, but there's no command to write it yet.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import toml

from shellsense.code_indexer import index_project
from shellsense.context import FailureContext, _read_stderr
from shellsense.prompt_builder import build_prompt
from shellsense.providers.base import Provider, ProviderAuthError, ProviderError
from shellsense.providers.groq_provider import GroqProvider
from shellsense.providers.ollama_provider import OllamaProvider
from shellsense.retriever import retrieve
from shellsense.vector_store import SHELLSENSE_HOME

LAST_FAILURE_PATH = SHELLSENSE_HOME / "last_failure.json"
CONFIG_PATH = SHELLSENSE_HOME / "config.toml"


def _save_last_failure(context: FailureContext) -> None:
    LAST_FAILURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAST_FAILURE_PATH.write_text(json.dumps(context.__dict__), encoding="utf-8")


def _load_last_failure() -> FailureContext | None:
    try:
        data = json.loads(LAST_FAILURE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return FailureContext(**data)


def _load_config() -> dict:
    try:
        return toml.load(CONFIG_PATH)
    except (OSError, toml.TomlDecodeError):
        return {}


def _build_providers() -> list[Provider]:
    """Providers to try, in order: Groq first if a key is configured, Ollama always
    last as the free, keyless fallback. Built fresh per call so a config change (or a
    key added mid-session) takes effect on the next explanation."""
    config = _load_config()
    providers: list[Provider] = []

    api_key = config.get("groq_api_key") or os.environ.get("GROQ_API_KEY")
    if api_key:
        kwargs = {"model": config["groq_model"]} if config.get("groq_model") else {}
        try:
            providers.append(GroqProvider(api_key=api_key, **kwargs))
        except ProviderAuthError:
            pass

    ollama_kwargs = {"model": config["ollama_model"]} if config.get("ollama_model") else {}
    providers.append(OllamaProvider(**ollama_kwargs))
    return providers


def _explain(context: FailureContext) -> None:
    chunks = retrieve(context)
    prompt = build_prompt(context, chunks)

    errors: list[str] = []
    for provider in _build_providers():
        try:
            print(provider.explain(prompt))
            return
        except ProviderError as exc:
            errors.append(f"{type(provider).__name__}: {exc}")

    print("shellsense: couldn't generate an explanation.", file=sys.stderr)
    for line in errors:
        print(f"  {line}", file=sys.stderr)


def _cmd_capture(args: argparse.Namespace) -> None:
    context = FailureContext(
        command=args.command,
        exit_code=args.exit_code,
        cwd=args.cwd,
        stderr=_read_stderr(args.stderr_file),
    )
    _save_last_failure(context)
    _explain(context)


def _cmd_explain_last(args: argparse.Namespace) -> None:
    context = _load_last_failure()
    if context is None:
        print("shellsense: no failure captured yet -- run a failing command first.", file=sys.stderr)
        return
    _explain(context)


def _cmd_index(args: argparse.Namespace) -> None:
    project_root = Path(args.path).resolve()
    collection = index_project(project_root)
    print(f"shellsense: indexed {collection.count()} chunk(s) from {project_root}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shellsense", description="Explain shell command failures using RAG.")
    subparsers = parser.add_subparsers(dest="subcommand")

    capture = subparsers.add_parser("capture", help="internal: invoked by hook.sh on every failed command")
    capture.add_argument("--command", required=True)
    capture.add_argument("--exit-code", required=True, type=int)
    capture.add_argument("--cwd", required=True)
    capture.add_argument("--stderr-file", default=None)
    capture.set_defaults(func=_cmd_capture)

    index = subparsers.add_parser("index", help="index the current project's code for retrieval")
    index.add_argument("path", nargs="?", default=".")
    index.set_defaults(func=_cmd_index)

    parser.set_defaults(func=_cmd_explain_last)
    return parser


def main() -> None:
    """Entry point registered as the `shellsense` console script."""
    parser = _build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
