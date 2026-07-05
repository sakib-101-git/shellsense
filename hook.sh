#!/usr/bin/env bash
#
# ShellSense shell integration hook (Bash; Zsh support follows once this works).
#
# Responsibility: hook into Bash's command-execution lifecycle to detect any command
# that exits non-zero, capture its context (command, exit code, stderr, cwd, recent
# history), and hand off to `context.py` for processing.
#
# Mechanism: a DEBUG trap + PROMPT_COMMAND pair — see Stage 2 write-up for the full
# explanation before this is implemented.
#
# Implemented in Stage 2.
