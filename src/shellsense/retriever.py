"""
Retrieves relevant context for a failed command.

Responsibilities:
- Embed the captured error context (command, stderr, etc.).
- Query both the bundled error knowledge base and the user's project code index.
- Merge and rank results from both sources into a single top-k set of chunks.

Cold-start behavior
--------------------
The error KB is always available (bundled with the package), but the per-project code
index is opt-in (`shellsense index`). If a project hasn't been indexed yet, retrieval
silently falls back to error-KB-only results rather than failing -- per CLAUDE.md,
a first-time user should get *some* working output before indexing anything.

Implemented in Stage 6.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shellsense.code_indexer import COLLECTION_NAME as CODE_COLLECTION_NAME
from shellsense.context import FailureContext
from shellsense.error_kb.loader import load_error_kb
from shellsense.vector_store import get_client, get_or_create_collection

DEFAULT_K = 5


@dataclass
class RetrievedChunk:
    source: str  # "error_kb" | "code"
    text: str
    distance: float
    metadata: dict


def _build_query_text(context: FailureContext) -> str:
    parts = [context.command]
    if context.stderr:
        parts.append(context.stderr)
    return "\n".join(parts)


def find_project_store(start: str | Path) -> Path | None:
    """Walk upward from `start` looking for a `.shellsense/` project index, the same
    way git searches upward for `.git`. Returns None if the project isn't indexed."""
    current = Path(start).resolve()
    for candidate in (current, *current.parents):
        store = candidate / ".shellsense"
        if store.is_dir():
            return store
    return None


def _query_collection(collection, query_text: str, k: int, source: str) -> list[RetrievedChunk]:
    if collection.count() == 0:
        return []
    results = collection.query(query_texts=[query_text], n_results=min(k, collection.count()))
    return [
        RetrievedChunk(source=source, text=text, distance=distance, metadata=metadata or {})
        for text, distance, metadata in zip(
            results["documents"][0], results["distances"][0], results["metadatas"][0]
        )
    ]


def retrieve(
    context: FailureContext,
    project_root: str | Path | None = None,
    k: int = DEFAULT_K,
    kb_directory: str | Path | None = None,
) -> list[RetrievedChunk]:
    """Return up to k chunks, merged from the error KB and (if indexed) the project code
    index, ranked by embedding distance ascending (both sources share one embedding
    function, so distances are directly comparable). `kb_directory` overrides where the
    error KB is loaded from (defaults to ~/.shellsense/kb_index) -- mainly for tests."""
    query_text = _build_query_text(context)

    results = _query_collection(load_error_kb(kb_directory), query_text, k, source="error_kb")

    store_path = find_project_store(project_root or context.cwd)
    if store_path is not None:
        client = get_client(store_path)
        if CODE_COLLECTION_NAME in {c.name for c in client.list_collections()}:
            code_collection = get_or_create_collection(client, CODE_COLLECTION_NAME)
            results += _query_collection(code_collection, query_text, k, source="code")

    results.sort(key=lambda chunk: chunk.distance)
    return results[:k]
