"""
Captures the context of a failed shell command.

Responsibilities:
- Receive the failed command, its exit code, and stderr output (passed in by hook.sh).
- Capture the current working directory.
- Package this into a structured object the retriever can embed and search on.

Implemented in Stage 2: capture + print only. Retrieval/generation come later
(see retriever.py, providers/) — this module just proves the hook can reliably
hand off a failure's details.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass


@dataclass
class FailureContext:
    command: str
    exit_code: int
    cwd: str
    stderr: str

    def summary(self) -> str:
        lines = [
            "shellsense caught a failure:",
            f"  command   : {self.command}",
            f"  exit code : {self.exit_code}",
            f"  cwd       : {self.cwd}",
        ]
        if self.stderr:
            lines.append("  stderr    :")
            lines.extend(f"    {line}" for line in self.stderr.splitlines())
        else:
            lines.append("  stderr    : (none captured)")
        return "\n".join(lines)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture a failed shell command's context.")
    parser.add_argument("--command", required=True)
    parser.add_argument("--exit-code", required=True, type=int)
    parser.add_argument("--cwd", required=True)
    parser.add_argument(
        "--stderr-file",
        default=None,
        help="Path to the file holding the command's captured stderr (written by hook.sh).",
    )
    return parser.parse_args()


def _read_stderr(stderr_file: str | None) -> str:
    if not stderr_file:
        return ""
    try:
        with open(stderr_file, "r", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def main() -> None:
    args = _parse_args()
    context = FailureContext(
        command=args.command,
        exit_code=args.exit_code,
        cwd=args.cwd,
        stderr=_read_stderr(args.stderr_file),
    )
    print(context.summary())


if __name__ == "__main__":
    main()
