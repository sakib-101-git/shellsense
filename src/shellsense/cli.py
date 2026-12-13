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
`--mode {auto,online,offline}` lets a user override that default per-invocation.

Stage 10 adds `shellsense config` (writes ~/.shellsense/config.toml, and never prints
the raw API key back) and a small on-disk cache so re-hitting the exact same failing
command+stderr doesn't re-run retrieval or burn a free-tier API call for an answer
that would be identical.

The default mode can be saved with `shellsense config --mode offline|online|auto`, so the
shell hook (which never passes --mode) respects it; a --mode flag still wins per run.

Heavy dependencies (Chroma, sentence-transformers, the Groq SDK) are imported only when
they're actually needed, so a cached answer or `shellsense config` returns instantly
instead of paying several seconds of import time on every failed command.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import toml

from shellsense import __version__
from shellsense.context import FailureContext, _read_stderr
from shellsense.paths import SHELLSENSE_HOME
from shellsense.prompt_builder import build_prompt
from shellsense.providers.base import Provider, ProviderAuthError, ProviderError

LAST_FAILURE_PATH = SHELLSENSE_HOME / "last_failure.json"
CONFIG_PATH = SHELLSENSE_HOME / "config.toml"
CACHE_PATH = SHELLSENSE_HOME / "cache.json"
CACHE_MAX_ENTRIES = 50
MODE_CHOICES = ("auto", "online", "offline")
# Long builds can dump megabytes to stderr. The useful part is almost always the end, and
# an unbounded prompt blows past free-tier token limits, so keep only the tail.
MAX_STDERR_CHARS = 6000


def retrieve(context: FailureContext, **kwargs):
    """Lazy wrapper around shellsense.retriever.retrieve (keeps Chroma off the fast path)."""
    from shellsense.retriever import retrieve as _retrieve

    return _retrieve(context, **kwargs)


def index_project(root, **kwargs):
    """Lazy wrapper around shellsense.code_indexer.index_project."""
    from shellsense.code_indexer import index_project as _index_project

    return _index_project(root, **kwargs)


def _save_last_failure(context: FailureContext) -> None:
    LAST_FAILURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAST_FAILURE_PATH.write_text(json.dumps(context.__dict__), encoding="utf-8")


def _load_last_failure() -> FailureContext | None:
    try:
        data = json.loads(LAST_FAILURE_PATH.read_text(encoding="utf-8"))
        return FailureContext(**data)
    except (OSError, ValueError, TypeError):
        return None


def _load_config() -> dict:
    try:
        return toml.load(CONFIG_PATH)
    except (OSError, toml.TomlDecodeError):
        return {}


def _build_providers(mode: str = "auto") -> list[Provider]:
    """Providers to try, in order, for the given mode.

    - "offline": Ollama only.
    - "online": Groq only (raises ProviderAuthError immediately if no key is
      configured -- the user asked specifically for online mode, so that error
      should surface rather than be swallowed).
    - "auto" (default): Groq first if a key is configured, Ollama always last as the
      free, keyless fallback.

    Built fresh per call so a config change (or a key added mid-session) takes effect
    on the next explanation.
    """
    from shellsense.providers.groq_provider import GroqProvider
    from shellsense.providers.ollama_provider import OllamaProvider

    config = _load_config()
    api_key = config.get("groq_api_key") or os.environ.get("GROQ_API_KEY")
    groq_kwargs = {"model": config["groq_model"]} if config.get("groq_model") else {}
    ollama_kwargs = {"model": config["ollama_model"]} if config.get("ollama_model") else {}

    if mode == "offline":
        return [OllamaProvider(**ollama_kwargs)]

    if mode == "online":
        return [GroqProvider(api_key=api_key, **groq_kwargs)]

    providers: list[Provider] = []
    if api_key:
        try:
            providers.append(GroqProvider(api_key=api_key, **groq_kwargs))
        except ProviderAuthError:
            pass
    providers.append(OllamaProvider(**ollama_kwargs))
    return providers


def _cache_key(context: FailureContext) -> str:
    raw = f"{context.command}\x00{context.exit_code}\x00{context.stderr}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_cache() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: dict) -> None:
    # Drop oldest entries first (dicts preserve insertion order) to keep the cache
    # file small -- this is a latency safeguard for repeated identical failures, not
    # a durable history, so unbounded growth isn't worth guarding against otherwise.
    while len(cache) > CACHE_MAX_ENTRIES:
        cache.pop(next(iter(cache)))
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass  # a cache we can't write is just a cache miss next time


def _resolve_mode(requested: str | None) -> str:
    """--mode on the command line wins, then `mode` in config.toml, then "auto"."""
    if requested in MODE_CHOICES:
        return requested
    configured = _load_config().get("mode")
    return configured if configured in MODE_CHOICES else "auto"


def _retrieve_safely(context: FailureContext) -> list:
    """Retrieval is a quality boost, not a requirement: if the local index can't be
    built (e.g. the embedding model hasn't been downloaded yet and there's no internet),
    still explain the failure from the command and stderr alone."""
    try:
        return retrieve(context)
    except Exception as exc:  # noqa: BLE001 -- any retrieval failure should degrade, not crash
        reason = (str(exc).strip().splitlines() or [""])[0][:120]
        print(
            f"shellsense: skipping reference lookup ({type(exc).__name__}: {reason})",
            file=sys.stderr,
        )
        return []


def _explain(context: FailureContext, mode: str = "auto") -> None:
    cache = _load_cache()
    key = _cache_key(context)
    if key in cache:
        print(cache[key])
        return

    try:
        providers = _build_providers(mode)
    except ProviderError as exc:
        print(f"shellsense: {exc}", file=sys.stderr)
        return

    chunks = _retrieve_safely(context)
    prompt = build_prompt(context, chunks)

    errors: list[str] = []
    for provider in providers:
        try:
            explanation = provider.explain(prompt)
        except ProviderError as exc:
            errors.append(f"{type(provider).__name__}: {exc}")
            continue

        print(explanation)
        cache[key] = explanation
        _save_cache(cache)
        return

    print("shellsense: couldn't generate an explanation.", file=sys.stderr)
    for line in errors:
        print(f"  {line}", file=sys.stderr)


def _tail(text: str, limit: int = MAX_STDERR_CHARS) -> str:
    if len(text) <= limit:
        return text
    return "[... earlier output trimmed ...]\n" + text[-limit:]


def _cmd_capture(args: argparse.Namespace) -> None:
    context = FailureContext(
        command=args.command,
        exit_code=args.exit_code,
        cwd=args.cwd,
        stderr=_tail(_read_stderr(args.stderr_file)),
    )
    try:
        _save_last_failure(context)
    except OSError:
        pass
    _explain(context, mode=_resolve_mode(getattr(args, "mode", None)))


def _cmd_explain_last(args: argparse.Namespace) -> None:
    context = _load_last_failure()
    if context is None:
        print("shellsense: no failure captured yet -- run a failing command first.", file=sys.stderr)
        return
    _explain(context, mode=_resolve_mode(getattr(args, "mode", None)))


def _cmd_index(args: argparse.Namespace) -> None:
    project_root = Path(args.path).resolve()
    collection = index_project(project_root)
    print(f"shellsense: indexed {collection.count()} chunk(s) from {project_root}")


def _redact(config: dict) -> dict:
    redacted = dict(config)
    key = redacted.get("groq_api_key")
    if key:
        redacted["groq_api_key"] = f"...{key[-4:]}" if len(key) > 4 else "***"
    return redacted


def _cmd_config(args: argparse.Namespace) -> None:
    config = _load_config()

    if args.show:
        print(toml.dumps(_redact(config)).strip() or "shellsense: no config set yet.")
        return

    if args.api_key is not None:
        config["groq_api_key"] = args.api_key
    if args.groq_model is not None:
        config["groq_model"] = args.groq_model
    if args.ollama_model is not None:
        config["ollama_model"] = args.ollama_model
    if args.default_mode is not None:
        config["mode"] = args.default_mode

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # config.toml can hold an API key: create it user-only from the start, rather than
    # writing it world-readable and tightening permissions afterwards.
    fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(toml.dumps(config))
    try:
        os.chmod(CONFIG_PATH, 0o600)  # also tighten a file left over from older versions
    except OSError:
        pass

    print(f"shellsense: config saved to {CONFIG_PATH}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shellsense", description="Explain shell command failures using RAG.")
    # default=SUPPRESS on both --mode flags: otherwise the `capture` subparser's default
    # silently overwrites `shellsense --mode offline capture ...`. An absent --mode then
    # falls back to the mode saved in config.toml (see _resolve_mode).
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--mode",
        choices=MODE_CHOICES,
        default=argparse.SUPPRESS,
        help="override the provider fallback chain for this run (default: config, else auto)",
    )
    subparsers = parser.add_subparsers(dest="subcommand")

    capture = subparsers.add_parser("capture", help="internal: invoked by hook.sh on every failed command")
    capture.add_argument("--command", required=True)
    capture.add_argument("--exit-code", required=True, type=int)
    capture.add_argument("--cwd", required=True)
    capture.add_argument("--stderr-file", default=None)
    capture.add_argument("--mode", choices=MODE_CHOICES, default=argparse.SUPPRESS)
    capture.set_defaults(func=_cmd_capture)

    index = subparsers.add_parser("index", help="index the current project's code for retrieval")
    index.add_argument("path", nargs="?", default=".")
    index.set_defaults(func=_cmd_index)

    config = subparsers.add_parser("config", help="view or set the provider/model/API key config")
    config.add_argument("--api-key", dest="api_key", default=None, help="Groq API key (free: https://console.groq.com/keys)")
    config.add_argument("--groq-model", dest="groq_model", default=None)
    config.add_argument("--ollama-model", dest="ollama_model", default=None)
    config.add_argument(
        "--mode",
        dest="default_mode",
        choices=MODE_CHOICES,
        default=None,
        help="save the default mode used by the shell hook (auto, online or offline)",
    )
    config.add_argument("--show", action="store_true", help="print the current config (API key redacted)")
    config.set_defaults(func=_cmd_config)

    parser.set_defaults(func=_cmd_explain_last)
    return parser


def main() -> None:
    """Entry point registered as the `shellsense` console script."""
    parser = _build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except KeyboardInterrupt:
        # Ctrl-C while an explanation is generating: return to the prompt quietly
        # instead of dumping a traceback into the user's terminal.
        print("", file=sys.stderr)
        sys.exit(130)


if __name__ == "__main__":
    main()
