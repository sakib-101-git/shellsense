"""
Retrieves relevant context for a failed command.

Responsibilities:
- Embed the captured error context (command, stderr, etc.).
- Query both the bundled error knowledge base and the user's project code index.
- Merge and rank results from both sources into a single top-k set of chunks.

Implemented in Stage 6.
"""
