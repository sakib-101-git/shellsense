from shellsense.context import FailureContext
from shellsense.prompt_builder import build_prompt
from shellsense.retriever import RetrievedChunk


def _context():
    return FailureContext(
        command="pip install nonexistent-pkg",
        exit_code=1,
        cwd="/home/user/project",
        stderr="ERROR: Could not find a version that satisfies the requirement",
    )


def test_build_prompt_includes_command_and_stderr():
    prompt = build_prompt(_context(), [])
    assert "pip install nonexistent-pkg" in prompt
    assert "Could not find a version" in prompt


def test_build_prompt_with_no_chunks_has_no_reference_section():
    prompt = build_prompt(_context(), [])
    assert "Reference material" not in prompt


def test_build_prompt_formats_error_kb_chunk_with_fix():
    chunk = RetrievedChunk(
        source="error_kb",
        text="ERROR: Could not find a version that satisfies the requirement",
        distance=0.1,
        metadata={"category": "pip", "fix": "Check the package name for typos on pypi.org."},
    )
    prompt = build_prompt(_context(), [chunk])
    assert "Known pip error pattern" in prompt
    assert "Suggested fix: Check the package name" in prompt


def test_build_prompt_formats_code_chunk_with_location():
    chunk = RetrievedChunk(
        source="code",
        text="def install(pkg):\n    ...",
        distance=0.2,
        metadata={"relpath": "src/installer.py", "start_line": 10, "end_line": 12},
    )
    prompt = build_prompt(_context(), [chunk])
    assert "src/installer.py (lines 10-12)" in prompt
    assert "def install(pkg)" in prompt


def test_build_prompt_orders_chunks_as_given():
    first = RetrievedChunk(source="error_kb", text="first", distance=0.1, metadata={})
    second = RetrievedChunk(source="error_kb", text="second", distance=0.2, metadata={})
    prompt = build_prompt(_context(), [first, second])
    assert prompt.index("first") < prompt.index("second")
