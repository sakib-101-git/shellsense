"""
Chunks and embeds a user's project codebase for local retrieval.

Responsibilities:
- Walk a project directory, respecting common ignore patterns (.git, node_modules, venv, etc.).
- Chunk source files at function/class granularity where feasible; fall back to fixed-size
  overlapping chunks for unsupported languages.
- Embed each chunk (via vector_store.py's embedding utility) and persist to a per-project
  `.shellsense/` Chroma store.
- Exposed via the `shellsense index` CLI command.

Chunking strategy
------------------
Python files are parsed with the `ast` module and chunked at top-level function/class
granularity, since that's the unit a human (or an LLM) actually reasons about when
debugging a traceback. Module-level code outside any function/class (imports, constants)
becomes its own "module" chunk. If a file fails to parse (e.g. it has a syntax error --
plausible, since this is exactly the kind of file that produces failures we're indexing
for), it silently falls back to fixed-size chunking rather than skipping the file.

Every other source file uses fixed-size, overlapping line chunks: a language-agnostic
approach that needs no per-language parser, with enough overlap that a chunk boundary
rarely splits the one relevant line away from its surrounding context.

Implemented in Stage 5.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path

from chromadb import Collection

from shellsense.vector_store import add_in_batches, collection_names, get_client, get_or_create_collection

COLLECTION_NAME = "code_index"

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env",
    ".env", "dist", "build", ".shellsense", ".pytest_cache", ".mypy_cache", ".tox",
    ".idea", ".vscode", "target", "site-packages", ".egg-info",
}

SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rs", ".c", ".h", ".cpp",
    ".hpp", ".cs", ".rb", ".php", ".sh", ".bash", ".zsh", ".sql",
}

MAX_FILE_SIZE_BYTES = 512_000  # skip anything larger; not source we should be chunking
FIXED_CHUNK_LINES = 40
FIXED_CHUNK_OVERLAP = 10


@dataclass
class CodeChunk:
    text: str
    relpath: str
    start_line: int
    end_line: int
    chunk_type: str  # "function" | "class" | "module" | "fixed"

    @property
    def id(self) -> str:
        return f"{self.relpath}:{self.start_line}-{self.end_line}"


def _is_ignored_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def iter_source_files(root: Path):
    """Yield source files under root, skipping ignored directories.

    Only directories *inside* root are checked against IGNORED_DIRS. (Checking the
    absolute path used to skip every file of a project that merely lived under a folder
    named e.g. `build`, `env` or `dist`.) Ignored directories are pruned before they're
    walked, so a big node_modules/ or .venv/ costs nothing.
    """
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not _is_ignored_dir(d))
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.suffix not in SOURCE_EXTENSIONS or not path.is_file():
                continue
            try:
                if path.stat().st_size > MAX_FILE_SIZE_BYTES:
                    continue
            except OSError:
                continue
            yield path


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def chunk_python_source(source: str, relpath: str) -> list[CodeChunk] | None:
    """Chunk Python source at top-level function/class granularity.

    Falls back to None (caller should use fixed-size chunking) if the source doesn't parse.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None

    lines = source.splitlines()
    chunks: list[CodeChunk] = []
    covered_lines: set[int] = set()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = min(
                (getattr(d, "lineno", node.lineno) for d in node.decorator_list),
                default=node.lineno,
            )
            end = node.end_lineno or node.lineno
            text = "\n".join(lines[start - 1 : end])
            chunk_type = "class" if isinstance(node, ast.ClassDef) else "function"
            chunks.append(CodeChunk(text=text, relpath=relpath, start_line=start, end_line=end, chunk_type=chunk_type))
            covered_lines.update(range(start, end + 1))

    # Module-level code (imports, constants, top-level statements) not part of any
    # function/class above becomes its own chunk, since it's often relevant context
    # (e.g. a global config value involved in the failure).
    preamble_lines = [
        (i + 1, line) for i, line in enumerate(lines) if (i + 1) not in covered_lines and line.strip()
    ]
    if preamble_lines:
        start = preamble_lines[0][0]
        end = preamble_lines[-1][0]
        text = "\n".join(lines[start - 1 : end])
        chunks.append(CodeChunk(text=text, relpath=relpath, start_line=start, end_line=end, chunk_type="module"))

    return chunks


def chunk_fixed_size(source: str, relpath: str, size: int = FIXED_CHUNK_LINES, overlap: int = FIXED_CHUNK_OVERLAP) -> list[CodeChunk]:
    """Language-agnostic fallback: fixed-size, overlapping line windows."""
    lines = source.splitlines()
    if not lines:
        return []

    chunks: list[CodeChunk] = []
    step = size - overlap
    start_idx = 0
    while start_idx < len(lines):
        end_idx = min(start_idx + size, len(lines))
        text = "\n".join(lines[start_idx:end_idx])
        if text.strip():
            chunks.append(
                CodeChunk(text=text, relpath=relpath, start_line=start_idx + 1, end_line=end_idx, chunk_type="fixed")
            )
        if end_idx == len(lines):
            break
        start_idx += step

    return chunks


def chunk_file(path: Path, root: Path) -> list[CodeChunk]:
    source = _read_text(path)
    if source is None or not source.strip():
        return []

    relpath = str(path.relative_to(root)).replace("\\", "/")

    if path.suffix == ".py":
        chunks = chunk_python_source(source, relpath)
        if chunks is not None:
            return chunks

    return chunk_fixed_size(source, relpath)


def index_project(root: str | Path, persist_directory: str | Path | None = None) -> Collection:
    """Chunk, embed, and persist every source file under root to its `.shellsense/` store.

    Full rebuild on every call: simpler and more correct than incremental diffing given
    this only runs on an explicit `shellsense index`, and guarantees deleted/renamed
    functions don't leave stale chunks behind.
    """
    root = Path(root).resolve()
    store_path = Path(persist_directory) if persist_directory else root / ".shellsense"

    client = get_client(store_path)
    # Keep the index out of the user's `git status` without touching their own .gitignore.
    gitignore = store_path / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("*\n")
    if COLLECTION_NAME in collection_names(client):
        client.delete_collection(COLLECTION_NAME)
    collection = get_or_create_collection(client, COLLECTION_NAME)

    all_chunks: list[CodeChunk] = []
    for path in iter_source_files(root):
        all_chunks.extend(chunk_file(path, root))

    if all_chunks:
        add_in_batches(
            client,
            collection,
            ids=[chunk.id for chunk in all_chunks],
            documents=[chunk.text for chunk in all_chunks],
            metadatas=[
                {
                    "relpath": chunk.relpath,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "chunk_type": chunk.chunk_type,
                }
                for chunk in all_chunks
            ],
        )

    return collection
