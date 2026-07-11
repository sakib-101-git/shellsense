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

EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# Per-user shellsense state (bundled error KB index, config, cache) lives here.
# Overridable via env var so tests never touch a real home directory.
SHELLSENSE_HOME = Path(os.environ.get("SHELLSENSE_HOME", str(Path.home() / ".shellsense")))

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
    return SentenceTransformerEmbeddingFunction(model_name=EMBEDDING_MODEL)


def get_client(persist_directory: str | Path) -> chromadb.ClientAPI:
    """Open (or create) an embedded, on-disk Chroma database at the given path."""
    path = Path(persist_directory)
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path), settings=_SETTINGS)


def get_or_create_collection(client: chromadb.ClientAPI, name: str) -> Collection:
    """Get or create a collection wired up to the shared local embedding function."""
    return client.get_or_create_collection(name=name, embedding_function=get_embedding_function())
