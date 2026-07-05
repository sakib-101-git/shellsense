"""
Abstract interface that every generation provider must implement.

Responsibilities:
- Define `explain(prompt: str) -> str` as the single contract providers must satisfy.
- Define typed exceptions (e.g. connectivity, auth, rate-limit) so callers like the `auto`
  fallback logic can distinguish failure modes without depending on provider internals.

Adding a new provider must only ever require a new file in this package — never changes
elsewhere (see CLAUDE.md Hard Constraints).

Implemented in Stage 7.
"""
