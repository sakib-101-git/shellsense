"""
Loads the bundled error-pattern knowledge base into the local vector store.

Responsibilities:
- Read the curated errors.jsonl bundled with the package.
- Embed each entry (signature + explanation) and persist it to a Chroma collection
  under the user's ~/.shellsense directory, built once and reused across every project
  (unlike the code index, which is per-project).
- Rebuild automatically whenever the bundled dataset's content changes (tracked by a
  hash stored next to the index), so any edit to errors.jsonl -- a new entry or a
  reworded one -- takes effect without a manual reset step.

retriever.py calls load_error_kb() to get this collection before querying it
alongside the per-project code index.

Implemented in Stage 4.
"""

from __future__ import annotations

import hashlib
import json
from importlib import resources
from pathlib import Path

from chromadb import Collection

from shellsense.vector_store import SHELLSENSE_HOME, get_client, get_or_create_collection

COLLECTION_NAME = "error_kb"
REQUIRED_FIELDS = {"id", "category", "signature", "explanation", "fix"}


HASH_FILENAME = "error_kb.sha256"


def _read_bundled_text() -> str:
    return resources.files("shellsense.error_kb").joinpath("errors.jsonl").read_text(encoding="utf-8")


def parse_entries(raw: str) -> list[dict]:
    """Parse and validate errors.jsonl content (one JSON object per non-blank line)."""
    entries = []
    seen_ids: set[str] = set()
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"errors.jsonl line {lineno} isn't valid JSON: {exc}") from exc
        missing = REQUIRED_FIELDS - entry.keys()
        if missing:
            raise ValueError(f"error_kb entry {entry.get('id', '?')!r} missing fields: {sorted(missing)}")
        if entry["id"] in seen_ids:
            raise ValueError(f"error_kb entry id {entry['id']!r} is used more than once")
        seen_ids.add(entry["id"])
        entries.append(entry)
    return entries


def _read_bundled_entries() -> list[dict]:
    return parse_entries(_read_bundled_text())


def load_error_kb(persist_directory: str | Path | None = None) -> Collection:
    """Return the error-KB Chroma collection, building or rebuilding it as needed."""
    store_path = Path(persist_directory or SHELLSENSE_HOME / "kb_index")
    client = get_client(store_path)
    raw = _read_bundled_text()
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    hash_file = store_path / HASH_FILENAME

    collection = get_or_create_collection(client, COLLECTION_NAME)
    try:
        stored_digest = hash_file.read_text(encoding="utf-8").strip()
    except OSError:
        stored_digest = None
    if stored_digest == digest and collection.count() > 0:
        return collection

    entries = parse_entries(raw)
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
    hash_file.write_text(digest + "\n", encoding="utf-8")
    return collection
