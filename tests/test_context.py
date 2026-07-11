import subprocess
import sys

from shellsense.context import FailureContext, _read_stderr


def test_summary_includes_all_fields():
    context = FailureContext(command="grep foo bar.txt", exit_code=2, cwd="/tmp/project", stderr="bar.txt: No such file or directory")
    summary = context.summary()

    assert "grep foo bar.txt" in summary
    assert "2" in summary
    assert "/tmp/project" in summary
    assert "No such file or directory" in summary


def test_summary_handles_missing_stderr():
    context = FailureContext(command="false", exit_code=1, cwd="/tmp", stderr="")
    assert "(none captured)" in context.summary()


def test_read_stderr_returns_empty_string_when_no_file_given():
    assert _read_stderr(None) == ""


def test_read_stderr_returns_empty_string_for_missing_file():
    assert _read_stderr("/nonexistent/path/should/not/exist") == ""


def test_read_stderr_reads_file_contents(tmp_path):
    stderr_file = tmp_path / "stderr.txt"
    stderr_file.write_text("cat: missing.txt: No such file or directory\n")

    assert _read_stderr(str(stderr_file)) == "cat: missing.txt: No such file or directory\n"


def test_main_prints_summary_via_cli():
    result = subprocess.run(
        [sys.executable, "-m", "shellsense.context", "--command", "ls /nope", "--exit-code", "2", "--cwd", "/tmp"],
        capture_output=True,
        text=True,
        check=True,
    )

    assert "ls /nope" in result.stdout
    assert "exit code : 2" in result.stdout
