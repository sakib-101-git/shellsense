#!/usr/bin/env bash
#
# Optional installer: installs the shellsense Python package (editable, from this
# checkout), checks for Ollama and pulls the default offline model if it's present,
# and wires hook.sh into the user's .bashrc. Safe to re-run -- every step is idempotent.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK_PATH="$SCRIPT_DIR/hook.sh"
DEFAULT_OLLAMA_MODEL="qwen2.5:1.5b"

echo "shellsense installer"
echo "---------------------"

# --- 1. Python package -------------------------------------------------------
if python3 -c "import shellsense" >/dev/null 2>&1; then
    echo "shellsense package already installed."
else
    echo "Installing the shellsense Python package..."
    pip install -e "$SCRIPT_DIR"
fi

# --- 2. Ollama (offline mode) -------------------------------------------------
if command -v ollama >/dev/null 2>&1; then
    echo "Ollama found. Pulling the default offline model ($DEFAULT_OLLAMA_MODEL)..."
    ollama pull "$DEFAULT_OLLAMA_MODEL"
else
    echo "Ollama isn't installed -- offline mode won't work until it is."
    echo "Install it from https://ollama.com, then re-run this script."
    echo "Online mode works without it: shellsense config --api-key <your-free-groq-key>"
fi

# --- 3. Shell hook -------------------------------------------------------------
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
