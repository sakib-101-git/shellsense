from shellsense.code_indexer import index_project
from shellsense.context import FailureContext
from shellsense.retriever import find_project_store, retrieve


def _context(command: str, stderr: str = "", cwd: str = ".") -> FailureContext:
    return FailureContext(command=command, exit_code=1, cwd=cwd, stderr=stderr)


def test_find_project_store_locates_ancestor_shellsense_dir(tmp_path):
    project = tmp_path / "project"
    nested = project / "src" / "pkg"
    nested.mkdir(parents=True)
    (project / ".shellsense").mkdir()

    assert find_project_store(nested) == project / ".shellsense"


def test_find_project_store_returns_none_when_unindexed(tmp_path):
    assert find_project_store(tmp_path) is None


def test_retrieve_falls_back_to_error_kb_only_when_project_unindexed(tmp_path):
    context = _context("git pull", stderr="fatal: refusing to merge unrelated histories", cwd=str(tmp_path))
    results = retrieve(context, project_root=tmp_path, kb_directory=tmp_path / "kb")

    assert results, "expected at least one result from the bundled error KB"
    assert all(r.source == "error_kb" for r in results)
    assert results[0].metadata["category"] == "git"


def test_retrieve_merges_code_index_results_when_available(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "auth.py").write_text(
        "def verify_token(token):\n"
        "    if not token:\n"
        "        raise ValueError('missing token')\n"
        "    return True\n"
    )
    index_project(project)

    context = _context(
        "python auth.py",
        stderr='Traceback (most recent call last):\n  File "auth.py", line 3, in verify_token\nValueError: missing token',
        cwd=str(project),
    )
    results = retrieve(context, kb_directory=tmp_path / "kb")

    sources = {r.source for r in results}
    assert "code" in sources
    code_hit = next(r for r in results if r.source == "code")
    assert "verify_token" in code_hit.text


def test_retrieve_respects_k(tmp_path):
    context = _context("pip install nonexistent-package", stderr="ERROR: Could not find a version that satisfies the requirement", cwd=str(tmp_path))
    results = retrieve(context, project_root=tmp_path, k=2, kb_directory=tmp_path / "kb")
    assert len(results) <= 2


def test_retrieve_results_sorted_by_ascending_distance(tmp_path):
    context = _context("npm install", stderr="npm ERR! code ENOENT no such file or directory, open 'package.json'", cwd=str(tmp_path))
    results = retrieve(context, project_root=tmp_path, kb_directory=tmp_path / "kb")

    distances = [r.distance for r in results]
    assert distances == sorted(distances)
