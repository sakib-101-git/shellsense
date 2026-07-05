"""
Captures the context of a failed shell command.

Responsibilities:
- Receive the failed command, its exit code, and stderr output (passed in by hook.sh).
- Capture the current working directory and the last few commands run before the failure.
- Package this into a structured object the retriever can embed and search on.

Implemented in Stage 2.
"""
