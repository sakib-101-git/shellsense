"""
CLI entry point for ShellSense.

Responsibilities:
- Parse command-line arguments and dispatch subcommands.
- `shellsense` (no args): explain the most recently captured shell failure.
- `shellsense config`: read/write ~/.shellsense/config.toml (mode, provider, API keys).
- `shellsense index`: manually trigger code_indexer.py on the current project.

Implemented incrementally from Stage 8, finalized in Stage 10.
"""


def main() -> None:
    """Entry point registered as the `shellsense` console script."""
    raise NotImplementedError("CLI is not implemented yet — see Stage 10 in CLAUDE.md")


if __name__ == "__main__":
    main()
