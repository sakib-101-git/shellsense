#!/usr/bin/env bash
#
# Installer: installs the shellsense Python package (editable, from this checkout),
# checks for Ollama and pulls the default offline model if it's present, downloads the
# local embedding model, and wires hook.sh into the user's .bashrc. Safe to re-run --
# every step is idempotent.
#
# Where the package goes:
#   - inside the virtualenv you have active, if any;
#   - otherwise into a private virtualenv at <this checkout>/.venv. That sidesteps
#     "externally-managed-environment" errors from system pip on Ubuntu 23.04+,
#     Debian 12+ and Fedora, and hook.sh finds it there automatically.
#
# Environment knobs:
#   SHELLSENSE_TORCH=default   install the default PyTorch build instead of the much
#                              smaller CPU-only one (embeddings run fine on CPU).
#   PYTHON=/path/to/python3    pick the Python interpreter to use.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK_PATH="$SCRIPT_DIR/hook.sh"
DEFAULT_OLLAMA_MODEL="qwen2.5:1.5b"
PYTHON="${PYTHON:-python3}"

echo "shellsense installer"
echo "---------------------"

# --- 1. Python package -------------------------------------------------------
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "error: $PYTHON not found. Install Python 3.9 or newer first." >&2
    exit 1
fi
if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "error: shellsense needs Python 3.9 or newer ($("$PYTHON" --version 2>&1) found)." >&2
    exit 1
fi

if [[ -n "${VIRTUAL_ENV:-}" ]]; then
    VENV_DIR="$VIRTUAL_ENV"
    echo "Using your active virtualenv: $VENV_DIR"
else
    VENV_DIR="$SCRIPT_DIR/.venv"
    if [[ ! -x "$VENV_DIR/bin/python" ]]; then
        echo "Creating a private virtualenv at $VENV_DIR ..."
        if ! "$PYTHON" -m venv "$VENV_DIR"; then
            echo "error: couldn't create a virtualenv. On Debian/Ubuntu: sudo apt install python3-venv" >&2
            exit 1
        fi
    fi
fi
VENV_PY="$VENV_DIR/bin/python"

"$VENV_PY" -m pip install --quiet --upgrade pip

# sentence-transformers depends on PyTorch, whose default Linux wheel bundles CUDA
# (several GB). ShellSense only embeds short snippets, which is fast on CPU, so install
# the CPU-only build first unless asked not to.
if [[ "$(uname -s)" == "Linux" && "${SHELLSENSE_TORCH:-cpu}" == "cpu" ]] \
    && ! "$VENV_PY" -c 'import torch' >/dev/null 2>&1; then
    echo "Installing CPU-only PyTorch (set SHELLSENSE_TORCH=default to skip)..."
    "$VENV_PY" -m pip install --quiet torch --index-url https://download.pytorch.org/whl/cpu \
        || echo "  (CPU-only PyTorch install failed; falling back to the default build.)"
fi

echo "Installing the shellsense Python package..."
"$VENV_PY" -m pip install --quiet -e "$SCRIPT_DIR"

# --- 2. Local embedding model ---------------------------------------------------
# Retrieval always runs locally. Download the small embedding model now, while you're
# online, so later explanations (including fully offline ones) don't have to.
echo "Downloading the local embedding model (one time, ~90 MB)..."
if ! "$VENV_PY" -c 'from shellsense.vector_store import get_embedding_function; get_embedding_function()([""])' >/dev/null 2>&1; then
    echo "  Couldn't download it right now. ShellSense will still explain failures, and"
    echo "  will fetch the model the next time it runs with an internet connection."
fi

# --- 3. Ollama (offline mode) -------------------------------------------------
if command -v ollama >/dev/null 2>&1; then
    echo "Ollama found. Pulling the default offline model ($DEFAULT_OLLAMA_MODEL)..."
    ollama pull "$DEFAULT_OLLAMA_MODEL" || echo "  Couldn't pull it (is 'ollama serve' running?). Re-run this script later."
else
    echo "Ollama isn't installed -- offline mode won't work until it is."
    echo "Install it from https://ollama.com, then re-run this script."
    echo "Online mode works without it: shellsense config --api-key <your-free-groq-key>"
fi

# --- 4. Shell hook -------------------------------------------------------------
current_shell="$(basename "${SHELL:-bash}")"
if [[ "$current_shell" != "bash" ]]; then
    echo "Detected shell: $current_shell. Only Bash is supported for now (Zsh support is planned)."
    echo "You can still try it in a Bash session: source \"$HOOK_PATH\""
    exit 0
fi

RC_FILE="$HOME/.bashrc"
SOURCE_LINE="source \"$HOOK_PATH\""

if [[ -f "$RC_FILE" ]] && grep -qF "$SOURCE_LINE" "$RC_FILE"; then
    echo "Hook already installed in $RC_FILE."
else
    {
        echo ""
        echo "# shellsense: explain failed shell commands"
        echo "$SOURCE_LINE"
    } >> "$RC_FILE"
    echo "Added the shellsense hook to $RC_FILE."
fi

echo ""
echo "Done. Start a new shell (or run: source $RC_FILE) to activate shellsense."
