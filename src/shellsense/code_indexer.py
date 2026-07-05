"""
Chunks and embeds a user's project codebase for local retrieval.

Responsibilities:
- Walk a project directory, respecting common ignore patterns (.git, node_modules, venv, etc.).
- Chunk source files at function/class granularity where feasible; fall back to fixed-size
  overlapping chunks for unsupported languages.
- Embed each chunk (via vector_store.py's embedding utility) and persist to a per-project
  `.shellsense/` Chroma store.
- Exposed via the `shellsense index` CLI command.

Implemented in Stage 5.
"""
