#!/usr/bin/env bash
#
# ShellSense shell integration hook (Bash; Zsh support is planned).
#
# Source this from ~/.bashrc (install.sh does that for you). Set SHELLSENSE_DISABLE=1
# before it's sourced to turn ShellSense off for a session.
#
# Mechanism
# ---------
# Bash gives us two hook points, and we need both:
#
#   - `trap '...' DEBUG` fires right before every simple command executes, with
#     $BASH_COMMAND holding the text of the command about to run. We use it to
#     remember what's about to run, and to notice that a command line really started.
#   - PROMPT_COMMAND runs right after a command finishes, just before Bash redraws
#     the prompt. Its first line captures $? immediately (it gets clobbered the
#     instant anything else runs), so this is where we detect failure and hand
#     off to `shellsense capture`. It hands $? back unchanged afterwards, so a
#     prompt that shows the last exit status keeps working.
#
# Only a command line that actually ran is explained: pressing Enter on an empty
# prompt (or Ctrl-C at the prompt) leaves $? at its old value, and without the
# "a command started" flag below the same failure would be explained again and
# again. Exit codes 130 (Ctrl-C) and 148 (Ctrl-Z) are the user's own doing, so
# they're skipped too.
#
# stderr capture
# --------------
# Neither hook gives us "the stderr of the command that just ran" directly, so
# fd 2 is rewired once per session: fd 3 keeps a copy of the real terminal
# stderr, and fd 2 is redirected through `tee`, which writes every byte both to
# the terminal (via fd 3, so output looks unchanged) and to a per-session
# capture file.
#
# IMPORTANT: bash prints PS1 itself to fd 2, not fd 1 — precisely so that
# piping a script's stdout never swallows the prompt. That means our tee'd
# capture file would otherwise pick up prompt escape codes on every prompt
# redraw. We avoid this by truncating the capture file when a new command line
# starts (the first DEBUG trap after a prompt), so anything the prompt wrote is
# discarded and the file holds the stderr of the whole command line that just ran.
#
# Known limitations:
#   - `tee` runs asynchronously (process substitution), so there's a small race
#     between a chatty command exiting and `tee` finishing its last write before
#     the capture file is read.
#   - Because stderr is a pipe rather than the terminal, some programs turn off
#     colours or progress bars on stderr while ShellSense is active.
#   - Bash has a single DEBUG trap. Tools that also use it (bash-preexec, and
#     prompts built on it) will be overridden by whichever is sourced last.

# Interactive Bash only: never touch stderr of scripts or non-interactive shells
# that happen to source ~/.bashrc.
[[ -n "${BASH_VERSION:-}" ]] || return 0 2>/dev/null || exit 0
[[ $- == *i* ]] || return 0
[[ -n "${SHELLSENSE_DISABLE:-}" ]] && return 0

# --- Find the shellsense command -------------------------------------------------
# Prefer an explicit SHELLSENSE_BIN, then the virtualenv install.sh creates next to
# this file, then a `shellsense` on PATH, then a python3 that can import the package.
__shellsense_hook_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
__shellsense_cmd=()
if [[ -n "${SHELLSENSE_BIN:-}" && -x "${SHELLSENSE_BIN}" ]]; then
    __shellsense_cmd=("$SHELLSENSE_BIN")
elif [[ -x "$__shellsense_hook_dir/.venv/bin/shellsense" ]]; then
    __shellsense_cmd=("$__shellsense_hook_dir/.venv/bin/shellsense")
elif type -P shellsense >/dev/null 2>&1; then
    __shellsense_cmd=("$(type -P shellsense)")
elif command -v python3 >/dev/null 2>&1 && python3 -c 'import shellsense' >/dev/null 2>&1; then
    __shellsense_cmd=(python3 -m shellsense.cli)
else
    echo "shellsense: the shellsense package isn't installed, so the hook is off. Run install.sh in $__shellsense_hook_dir." >&2
    return 0
fi

# Make `shellsense index`, `shellsense config` etc. work even when the package lives
# in a virtualenv that isn't on PATH.
if ! type -P shellsense >/dev/null 2>&1; then
    shellsense() { "${__shellsense_cmd[@]}" "$@"; }
fi

# --- One-time session setup (safe to source this file again) -----------------------
if [[ -z "${__shellsense_initialized:-}" ]]; then
    __shellsense_initialized=1
    __shellsense_last_command=""
    __shellsense_precmd_running=0
    __shellsense_at_prompt=1
    __shellsense_command_ran=0
    __shellsense_stderr_file="$(mktemp "${TMPDIR:-/tmp}/shellsense_stderr.XXXXXX")"

    # Look at the user's EXIT trap before adding ours. (Read through a file, not
    # $(...): a command substitution runs in a subshell, which can't see it.)
    trap -p EXIT > "$__shellsense_stderr_file"
    IFS= read -r -d '' __shellsense_existing_exit < "$__shellsense_stderr_file"
    : > "$__shellsense_stderr_file"

    # Clean up the capture file on exit, unless the user already has an EXIT trap
    # (we won't overwrite theirs; mktemp makes the file private to the user anyway).
    if [[ -z "$__shellsense_existing_exit" ]]; then
        trap 'rm -f "$__shellsense_stderr_file"' EXIT
    fi
    unset __shellsense_existing_exit

    exec 3>&2
    exec 2> >(tee -a "$__shellsense_stderr_file" >&3)
fi

# True if $1 is one of the commands PROMPT_COMMAND runs (those fire DEBUG too).
__shellsense_in_prompt_command() {
    local part parts
    IFS=$';\n' read -r -d '' -a parts <<< "${PROMPT_COMMAND[*]}"
    for part in "${parts[@]}"; do
        part="${part#"${part%%[![:space:]]*}"}"
        part="${part%"${part##*[![:space:]]}"}"
        [[ -n "$part" && "$part" == "$1" ]] && return 0
    done
    return 1
}

__shellsense_preexec() {
    # Bail out while PROMPT_COMMAND itself is running — guards against re-entrancy
    # in case the user's shell has `functrace`/`extdebug` enabled.
    [[ $__shellsense_precmd_running -eq 1 ]] && return
    [[ -n "${COMP_LINE:-}" ]] && return   # tab completion, not a command
    case "$BASH_COMMAND" in
        __shellsense_*) return ;;
    esac
    __shellsense_in_prompt_command "$BASH_COMMAND" && return

    if [[ $__shellsense_at_prompt -eq 1 ]]; then
        # First command of a new command line: start a fresh stderr capture,
        # discarding whatever the prompt redraw wrote.
        __shellsense_at_prompt=0
        __shellsense_command_ran=1
        : > "$__shellsense_stderr_file"
    fi
    __shellsense_last_command="$BASH_COMMAND"
}

__shellsense_precmd() {
    local exit_code=$?   # must be the very first thing in this function
    __shellsense_precmd_running=1

    if [[ $__shellsense_command_ran -eq 1 ]]; then
        __shellsense_command_ran=0
        case "$exit_code" in
            0|130|148) ;;
            *)
                "${__shellsense_cmd[@]}" capture \
                    --command="$__shellsense_last_command" \
                    --exit-code="$exit_code" \
                    --cwd="$PWD" \
                    --stderr-file="$__shellsense_stderr_file" 2>&3
                ;;
        esac
    fi

    __shellsense_at_prompt=1
    __shellsense_precmd_running=0
    return "$exit_code"   # leave $? as the user's command set it
}

trap '__shellsense_preexec' DEBUG

if [[ "${PROMPT_COMMAND[*]}" != *__shellsense_precmd* ]]; then
    PROMPT_COMMAND="__shellsense_precmd${PROMPT_COMMAND:+; $PROMPT_COMMAND}"
fi
