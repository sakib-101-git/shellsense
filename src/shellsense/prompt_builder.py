"""
Assembles retrieved context and captured error details into a single prompt for the
generation provider.

Responsibilities:
- Combine the failed command's details (command, exit code, cwd, stderr) with the top-k
  chunks retrieved from the error KB and project code index into one structured prompt.
- Keep the prompt provider-agnostic -- it's plain text handed to whichever Provider is
  configured (see providers/base.py).

Implemented in Stage 8. Not listed as a separate file in CLAUDE.md's directory tree, but
called out explicitly in BUILD_PROMPT.md's Stage 8 -- assembling a prompt from retrieved
chunks is a distinct, single responsibility that doesn't belong in retriever.py (which
only searches) or providers/ (which only calls a model).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from shellsense.context import FailureContext

if TYPE_CHECKING:  # imported lazily: retriever pulls in Chroma, which is slow to load
    from shellsense.retriever import RetrievedChunk

SYSTEM_PREAMBLE = (
    "You are shellsense, a terminal assistant that explains why a shell command just "
    "failed and how to fix it. Be concise and concrete: a short explanation of the root "
    "cause, then a suggested fix. Use the reference material below only if it's relevant "
    "to this specific failure -- ignore anything that doesn't apply."
)


def _format_chunk(chunk: RetrievedChunk, index: int) -> str:
    if chunk.source == "error_kb":
        category = chunk.metadata.get("category", "general")
        fix = chunk.metadata.get("fix")
        header = f"[Reference {index}] Known {category} error pattern"
        body = chunk.text if not fix else f"{chunk.text}\nSuggested fix: {fix}"
    else:
        relpath = chunk.metadata.get("relpath", "?")
        start = chunk.metadata.get("start_line", "?")
        end = chunk.metadata.get("end_line", "?")
        header = f"[Reference {index}] From your project: {relpath} (lines {start}-{end})"
        body = chunk.text
    return f"{header}\n{body}"


def build_prompt(context: FailureContext, chunks: list[RetrievedChunk]) -> str:
    """Build the full prompt to send to a generation provider."""
    sections = [SYSTEM_PREAMBLE, "", "Failed command:", context.summary()]

    if chunks:
        sections += ["", "Reference material (most relevant first):"]
        for i, chunk in enumerate(chunks, start=1):
            sections += ["", _format_chunk(chunk, i)]

    sections += ["", "Explain what went wrong and how to fix it, in 3-5 sentences."]
    return "\n".join(sections)
