"""
Loads the bundled error-pattern knowledge base into the local vector store.

Responsibilities:
- Read the curated errors.jsonl bundled with the package.
- Embed each entry (signature + explanation) and persist it to a Chroma collection
  under the user's ~/.shellsense directory, built once and reused across every project
  (unlike the code index, which is per-project).
- Rebuild automatically if the bundled dataset's entry count changes, so edits to
  errors.jsonl take effect without a manual reset step.

retriever.py calls load_error_kb() to get this collection before querying it
alongside the per-project code index.

Implemented in Stage 4.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from chromadb import Collection

from shellsense.vector_store import SHELLSENSE_HOME, get_client, get_or_create_collection

COLLECTION_NAME = "error_kb"
REQUIRED_FIELDS = {"id", "category", "signature", "explanation", "fix"}


def _read_bundled_entries() -> list[dict]:
    raw = resources.files("shellsense.error_kb").joinpath("errors.jsonl").read_text(encoding="utf-8")
    entries = [json.loads(line) for line in raw.splitlines() if line.strip()]
    for entry in entries:
        missing = REQUIRED_FIELDS - entry.keys()
        if missing:
            raise ValueError(f"error_kb entry {entry.get('id', '?')!r} missing fields: {missing}")
    return entries


def load_error_kb(persist_directory: str | Path | None = None) -> Collection:
    """Return the error-KB Chroma collection, building or rebuilding it as needed."""
    client = get_client(persist_directory or SHELLSENSE_HOME / "kb_index")
    entries = _read_bundled_entries()
    collection = get_or_create_collection(client, COLLECTION_NAME)

    if collection.count() == len(entries):
        return collection

    if collection.count() > 0:
        client.delete_collection(COLLECTION_NAME)
        collection = get_or_create_collection(client, COLLECTION_NAME)

    collection.add(
        ids=[entry["id"] for entry in entries],
        documents=[f"{entry['signature']} — {entry['explanation']}" for entry in entries],
        metadatas=[
            {"category": entry["category"], "signature": entry["signature"], "fix": entry["fix"]}
            for entry in entries
        ],
    )
    return collection
