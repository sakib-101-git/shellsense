"""
CLI entry point for ShellSense.

Responsibilities:
- Parse command-line arguments and dispatch subcommands.
- `shellsense` (no args): explain the most recently captured shell failure.
- `shellsense capture`: internal -- invoked by hook.sh on every failed command; captures,
  persists, and immediately explains the failure.
- `shellsense index`: manually trigger code_indexer.py on the current project.
- `shellsense config`: read/write ~/.shellsense/config.toml (mode, provider, API keys).

`capture`/explain-last implemented in Stage 8 (Ollama-only). `config` and provider
selection (Groq default + Ollama fallback) land in Stages 9-10.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from shellsense.code_indexer import index_project
from shellsense.context import FailureContext, _read_stderr
from shellsense.prompt_builder import build_prompt
from shellsense.providers.base import Provider, ProviderError
from shellsense.providers.ollama_provider import OllamaProvider
from shellsense.retriever import retrieve
from shellsense.vector_store import SHELLSENSE_HOME

LAST_FAILURE_PATH = SHELLSENSE_HOME / "last_failure.json"


def _save_last_failure(context: FailureContext) -> None:
    LAST_FAILURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAST_FAILURE_PATH.write_text(json.dumps(context.__dict__), encoding="utf-8")


def _load_last_failure() -> FailureContext | None:
    try:
        data = json.loads(LAST_FAILURE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return FailureContext(**data)


def _resolve_provider() -> Provider:
    # Stage 9 adds Groq-default + auth/rate-limit/connectivity fallback to Ollama here.
    return OllamaProvider()


def _explain(context: FailureContext) -> None:
    chunks = retrieve(context)
    prompt = build_prompt(context, chunks)
    try:
        explanation = _resolve_provider().explain(prompt)
    except ProviderError as exc:
        print(f"shellsense: couldn't generate an explanation ({exc})", file=sys.stderr)
        return
    print(explanation)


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
