import textwrap

from shellsense.code_indexer import (
    chunk_fixed_size,
    chunk_python_source,
    index_project,
    iter_source_files,
)

PYTHON_SAMPLE = textwrap.dedent(
    '''
    import os

    CONFIG_PATH = "/etc/shellsense.toml"

    def load_config(path):
        with open(path) as f:
            return f.read()

    class ConfigError(Exception):
        pass
    '''
).strip("\n")


def test_chunk_python_source_splits_functions_and_classes():
    chunks = chunk_python_source(PYTHON_SAMPLE, "config.py")
    types = {c.chunk_type for c in chunks}
    assert "function" in types
    assert "class" in types
    assert "module" in types

    function_chunk = next(c for c in chunks if c.chunk_type == "function")
    assert "def load_config" in function_chunk.text

    module_chunk = next(c for c in chunks if c.chunk_type == "module")
    assert "CONFIG_PATH" in module_chunk.text
    assert "def load_config" not in module_chunk.text


def test_chunk_python_source_falls_back_to_none_on_syntax_error():
    assert chunk_python_source("def broken(:\n    pass", "bad.py") is None


def test_chunk_fixed_size_overlaps_windows():
    source = "\n".join(f"line {i}" for i in range(1, 101))
    chunks = chunk_fixed_size(source, "notes.txt", size=40, overlap=10)

    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 40
    assert chunks[1].start_line == 31  # step = size - overlap = 30
    assert chunks[-1].end_line == 100


def test_iter_source_files_skips_ignored_dirs(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("x = 1\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("var x = 1;\n")
    (tmp_path / "notes.md").write_text("# not source\n")

    found = {p.name for p in iter_source_files(tmp_path)}
    assert found == {"main.py"}


def test_index_project_builds_queryable_collection(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "auth.py").write_text(
        textwrap.dedent(
            '''
            def verify_token(token):
                if not token:
                    raise ValueError("missing token")
                return True
            '''
        ).strip("\n")
        + "\n"
    )

    collection = index_project(project)
    assert collection.count() >= 1

    results = collection.query(query_texts=["token verification raises ValueError"], n_results=1)
    assert "verify_token" in results["documents"][0][0]


def test_index_project_is_idempotent_rebuild(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "a.py").write_text("def f():\n    return 1\n")

    first = index_project(project)
    first_count = first.count()

    second = index_project(project)
    assert second.count() == first_count
