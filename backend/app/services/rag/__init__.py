"""
RAG (Retrieval-Augmented Generation) system
For code indexing and semantic retrieval

 v2.0 Improvements:
- Supports embedded model change detection and automatic reconstruction
- Supports incremental index updates (file-based hash)
- Support index version control and status query
"""

from .splitter import CodeSplitter, CodeChunk
from .embeddings import EmbeddingService
from .indexer import (
    CodeIndexer,
    IndexingProgress,
    IndexingResult,
    IndexStatus,
    IndexUpdateMode,
    INDEX_VERSION,
)
from .retriever import CodeRetriever

__all__ = [
    "CodeSplitter",
    "CodeChunk",
    "EmbeddingService",
    "CodeIndexer",
    "CodeRetriever",
    "IndexingProgress",
    "IndexingResult",
    "IndexStatus",
    "IndexUpdateMode",
    "INDEX_VERSION",
]

