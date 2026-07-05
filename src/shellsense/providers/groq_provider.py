"""
Online generation provider using Groq's free-tier API.

Responsibilities:
- Implement `explain(prompt: str) -> str` by calling the Groq chat completions API.
- Default model: llama-3.1-8b-instant (see CLAUDE.md Model & Provider Defaults table).
- Requires a user-supplied, free API key stored in ~/.shellsense/config.toml.

Implemented in Stage 9.
"""
