#!/usr/bin/env bash
#
# ShellSense shell integration hook (Bash; Zsh support follows once this works).
#
# Mechanism
# ---------
# Bash gives us two hook points, and we need both:
#
#   - `trap '...' DEBUG` fires right before every simple command executes, with
#     $BASH_COMMAND holding the text of the command about to run. We use it only
#     to remember what's about to run.
#   - PROMPT_COMMAND runs right after a command finishes, just before Bash redraws
#     the prompt. Its first line captures $? immediately (it gets clobbered the
#     instant anything else runs), so this is where we detect failure and hand
#     off to context.py.
#
# stderr capture
# --------------
# Neither hook gives us "the stderr of the command that just ran" directly, so
# fd 2 is rewired once per session: fd 3 keeps a copy of the real terminal
# stderr, and fd 2 is redirected through `tee`, which writes every byte both to
# the terminal (via fd 3, so output looks unchanged) and to a per-session
# capture file. PROMPT_COMMAND reads that file after each command and truncates
# it, so it always holds only the stderr of the command that just ran.
#
# IMPORTANT: bash prints PS1 itself to fd 2, not fd 1 — precisely so that
# piping a script's stdout never swallows the prompt. That means our tee'd
# capture file would otherwise pick up prompt escape codes on every prompt
# redraw, wrapped around the command we actually care about. We avoid this by
# truncating the capture file at the *start* of the DEBUG trap (right before
# a real command runs) instead of at the end of PROMPT_COMMAND — so anything
# the prompt wrote since the last command is discarded before the next
# command's real stderr starts accumulating.
#
# Known limitation: `tee` runs asynchronously (process substitution), so
# there's a small race between a chatty command exiting and `tee` finishing
# its last write before PROMPT_COMMAND reads the file. Acceptable for this
# proof-of-fire stage; revisit if testing shows dropped stderr.

if [[ -z "$__shellsense_initialized" ]]; then
    __shellsense_initialized=1
    __shellsense_last_command=""
    __shellsense_precmd_running=0
    __shellsense_stderr_file="$(mktemp "${TMPDIR:-/tmp}/shellsense_stderr.XXXXXX")"

    exec 3>&2
    exec 2> >(tee -a "$__shellsense_stderr_file" >&3)

    trap 'rm -f "$__shellsense_stderr_file"' EXIT
fi

__shellsense_preexec() {
    # Fires before every simple command. Bail out while PROMPT_COMMAND itself
    # is running — guards against re-entrancy in case the user's shell has
    # `functrace`/`extdebug` enabled, which would otherwise make DEBUG fire for
    # commands *inside* __shellsense_precmd too (e.g. the python3 call below),
    # corrupting the command we're tracking.
    [[ $__shellsense_precmd_running -eq 1 ]] && return
    case "$BASH_COMMAND" in
        __shellsense_precmd*) return ;;
    esac

    # Discard anything written to stderr since the last real command (i.e. the
    # prompt redraw) so this command starts with a clean capture file.
    : > "$__shellsense_stderr_file"
    __shellsense_last_command="$BASH_COMMAND"
}

__shellsense_precmd() {
    local exit_code=$?   # must be the very first thing in this function
    __shellsense_precmd_running=1

    if [[ $exit_code -ne 0 ]]; then
        python3 -m shellsense.cli capture \
            --command "$__shellsense_last_command" \
            --exit-code "$exit_code" \
            --cwd "$PWD" \
            --stderr-file "$__shellsense_stderr_file"
    fi

    __shellsense_precmd_running=0
}

trap '__shellsense_preexec' DEBUG
PROMPT_COMMAND="__shellsense_precmd${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
