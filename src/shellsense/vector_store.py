"""
Local, embedded vector store wrapper (Chroma) plus the shared embedding utility.

Responsibilities:
- Wrap ChromaDB in embedded (no-server) mode for both the error KB and per-project code indexes.
- Provide a shared embedding function using sentence-transformers (all-MiniLM-L6-v2), so
  embeddings are always computed locally regardless of the configured generation provider.

Implemented in Stage 3.
"""
