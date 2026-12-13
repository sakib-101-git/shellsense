"""
Local, embedded vector store wrapper (Chroma) plus the shared embedding utility.

Responsibilities:
- Wrap ChromaDB in embedded (no-server) mode for both the error KB and per-project code indexes.
- Provide a shared embedding function using sentence-transformers (all-MiniLM-L6-v2), so
  embeddings are always computed locally regardless of the configured generation provider.

Implemented in Stage 3.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb import Collection
from chromadb.config import Settings
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from shellsense.paths import SHELLSENSE_HOME  # noqa: F401  (re-exported for callers)

EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Chroma defaults to phoning anonymized usage stats home (PostHog) on every client
# instantiation. CLAUDE.md's hard constraint requires zero network calls in offline
# mode, so telemetry is disabled unconditionally here rather than left configurable.
_SETTINGS = Settings(anonymized_telemetry=False)


@lru_cache(maxsize=1)
def get_embedding_function() -> SentenceTransformerEmbeddingFunction:
    """Return the shared local embedding function, loading the model once per process.

    Cached so every caller (error KB indexing, code indexing, retrieval) reuses the
    same in-memory model instead of reloading it from disk on every call.
    """
    _prefer_cached_model()
    return SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)


def _prefer_cached_model() -> None:
    """Once the embedding model is downloaded, load it without contacting Hugging Face.

    Otherwise every explanation makes a network round-trip just to check for a newer
    revision of the model (slow, and not what "embeddings run locally" promises). Users
    can still force an update by setting HF_HUB_OFFLINE=0 themselves.
    """
    try:
        from huggingface_hub import try_to_load_from_cache

        cached = try_to_load_from_cache(f"sentence-transformers/{EMBEDDING_MODEL}", "config.json")
    except Exception:
        return
    if isinstance(cached, str):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")


def get_client(persist_directory: str | Path) -> chromadb.ClientAPI:
    """Open (or create) an embedded, on-disk Chroma database at the given path."""
    path = Path(persist_directory)
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path), settings=_SETTINGS)


def get_or_create_collection(client: chromadb.ClientAPI, name: str) -> Collection:
    """Get or create a collection wired up to the shared local embedding function."""
    return client.get_or_create_collection(name=name, embedding_function=get_embedding_function())


def collection_names(client: chromadb.ClientAPI) -> set[str]:
    """Names of every collection in the client.

    Chroma 0.6.x returns plain names from list_collections(), while 0.4/0.5 and 1.x
    return Collection objects; accept either so any supported version works.
    """
    return {getattr(c, "name", c) for c in client.list_collections()}


def add_in_batches(client: chromadb.ClientAPI, collection: Collection, ids, documents, metadatas) -> None:
    """collection.add() in slices no larger than the server's maximum batch size.

    A single add() over that limit (5461 records in current Chroma) raises, which made
    indexing any large project fail outright.
    """
    try:
        batch = int(client.get_max_batch_size())
    except Exception:
        batch = 5000
    batch = max(1, batch)
    for start in range(0, len(ids), batch):
        end = start + batch
        collection.add(ids=ids[start:end], documents=documents[start:end], metadatas=metadatas[start:end])
