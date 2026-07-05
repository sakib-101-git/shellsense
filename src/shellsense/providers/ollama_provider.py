"""
Offline generation provider using a local Ollama model.

Responsibilities:
- Implement `explain(prompt: str) -> str` by calling a locally running Ollama server.
- Default model: qwen2.5:1.5b (see CLAUDE.md Model & Provider Defaults table).
- Must make zero network calls outside localhost — required to work with no internet.

Implemented in Stage 7.
"""
