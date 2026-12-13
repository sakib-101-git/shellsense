"""Filesystem locations for per-user ShellSense state.

Kept in its own tiny module (no heavy imports) so the CLI can find its config and cache
without loading Chroma or sentence-transformers first.
"""

from __future__ import annotations

import os
from pathlib import Path

# Per-user shellsense state (bundled error KB index, config, cache) lives here.
# Overridable via env var so tests never touch a real home directory.
SHELLSENSE_HOME = Path(os.environ.get("SHELLSENSE_HOME", str(Path.home() / ".shellsense")))
