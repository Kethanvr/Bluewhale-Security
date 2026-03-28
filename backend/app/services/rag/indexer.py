"""
code indexer
Chunk and index code into vector database

 v2.0 Improvements:
- Supports embedded model change detection and automatic reconstruction
- Supports incremental index updates (file-based hash)
- Support index version control and status query
"""

import os
import asyncio
import logging
import hashlib
import time
from typing import List, Dict, Any, Optional, AsyncGenerator, Callable, Set, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import json

from .splitter import CodeSplitter, CodeChunk
from .embeddings import EmbeddingService

logger = logging.getLogger(__name__)

# Index version number (incremented when index format changes)
INDEX_VERSION = "2.0"


# Supported text file extensions
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs",
    ".cpp", ".c", ".h", ".cc", ".hh", ".cs", ".php", ".rb",
    ".kt", ".swift", ".sql", ".sh", ".json", ".yml", ".yaml",
    ".xml", ".html", ".css", ".vue", ".svelte", ".md",
}

# Excluded directories
EXCLUDE_DIRS = {
    "node_modules", "vendor", "dist", "build", ".git",
    "__pycache__", ".pytest_cache", "coverage", ".nyc_output",
    ".vscode", ".idea", ".vs", "target", "out", "bin", "obj",
    "__MACOSX", ".next", ".nuxt", "venv", "env", ".env",
}

# Excluded files
EXCLUDE_FILES = {
    ".DS_Store", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "Cargo.lock", "poetry.lock", "composer.lock", "Gemfile.lock",
}


class IndexUpdateMode(Enum):
    """Index update mode"""
    FULL = "full"           # Full rebuild: delete old index and completely reindex
    INCREMENTAL = "incremental"  # Incremental update: update only changed files
    SMART = "smart"         # Intelligent mode: automatically select according to the situation


@dataclass
class IndexStatus:
    """Index status information"""
    collection_name: str
    exists: bool = False
    index_version: str = ""
    chunk_count: int = 0
    file_count: int = 0
    created_at: float = 0.0
    updated_at: float = 0.0
    embedding_provider: str = ""
    embedding_model: str = ""
    embedding_dimension: int = 0
    project_hash: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "collection_name": self.collection_name,
            "exists": self.exists,
            "index_version": self.index_version,
            "chunk_count": self.chunk_count,
            "file_count": self.file_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "embedding_provider": self.embedding_provider,
            "embedding_model": self.embedding_model,
            "embedding_dimension": self.embedding_dimension,
            "project_hash": self.project_hash,
        }


@dataclass
class IndexingProgress:
    """Index progress"""
    total_files: int = 0
    processed_files: int = 0
    total_chunks: int = 0
    indexed_chunks: int = 0
    current_file: str = ""
    errors: List[str] = None
    #  New: Incremental update statistics
    added_files: int = 0
    updated_files: int = 0
    deleted_files: int = 0
    skipped_files: int = 0
    update_mode: str = "full"
    #  New: Status message (for front-end display)
    status_message: str = ""

    def __post_init__(self):
        if self.errors is None:
            self.errors = []

    @property
    def progress_percentage(self) -> float:
        if self.total_files == 0:
            return 0.0
        return (self.processed_files / self.total_files) * 100


@dataclass
class IndexingResult:
    """Index results"""
    success: bool
    total_files: int
    indexed_files: int
    total_chunks: int
    errors: List[str]
    collection_name: str


class VectorStore:
    """Vector storage abstract base class"""

    async def initialize(self):
        """Initialize storage"""
        pass

    async def add_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Add document"""
        raise NotImplementedError

    async def upsert_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Update or insert document"""
        raise NotImplementedError

    async def delete_by_file_path(self, file_path: str) -> int:
        """Delete all documents of the specified file and return the number of deletions"""
        raise NotImplementedError

    async def delete_by_ids(self, ids: List[str]) -> int:
        """delete specified ID Documentation"""
        raise NotImplementedError

    async def query(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Query"""
        raise NotImplementedError

    async def delete_collection(self):
        """Delete collection"""
        raise NotImplementedError

    async def get_count(self) -> int:
        """Get the number of documents"""
        raise NotImplementedError

    async def get_all_file_paths(self) -> Set[str]:
        """Get all indexed file paths"""
        raise NotImplementedError

    async def get_file_hashes(self) -> Dict[str, str]:
        """Get all files hash mapping {file_path: hash}"""
        raise NotImplementedError

    def get_collection_metadata(self) -> Dict[str, Any]:
        """get collection Metadata"""
        raise NotImplementedError


class ChromaVectorStore(VectorStore):
    """
    Chroma vector storage

     v2.0 Improvements:
    - support embedding Configuration change detection
    - Support incremental updates (upsert,delete)
    - Support file-level index management
    """

    def __init__(
        self,
        collection_name: str,
        persist_directory: Optional[str] = None,
        embedding_config: Optional[Dict[str, Any]] = None,
    ):
        self.collection_name = collection_name
        self.persist_directory = persist_directory
        self.embedding_config = embedding_config or {}
        self._client = None
        self._collection = None
        self._is_new_collection = False

    async def initialize(self, force_recreate: bool = False):
        """
        initialization Chroma

        Args:
            force_recreate: Whether to force rebuild collection
        """
        try:
            import chromadb
            from chromadb.config import Settings

            if self.persist_directory:
                self._client = chromadb.PersistentClient(
                    path=self.persist_directory,
                    settings=Settings(anonymized_telemetry=False),
                )
            else:
                self._client = chromadb.Client(
                    settings=Settings(anonymized_telemetry=False),
                )

            # Check collection exists
            existing_collections = [c.name for c in self._client.list_collections()]
            collection_exists = self.collection_name in existing_collections

            # If you need to force rebuild, delete it first
            if force_recreate and collection_exists:
                logger.info(f"understandable contextual format forced rebuild: delete old collection '{self.collection_name}'")
                self._client.delete_collection(name=self.collection_name)
                collection_exists = False

            # build collection Metadata
            current_time = time.time()
            collection_metadata = {
                "hnsw:space": "cosine",
                "index_version": INDEX_VERSION,
            }

            if self.embedding_config:
                collection_metadata["embedding_provider"] = self.embedding_config.get("provider", "openai")
                collection_metadata["embedding_model"] = self.embedding_config.get("model", "text-embedding-3-small")
                collection_metadata["embedding_dimension"] = self.embedding_config.get("dimension", 1536)
                if self.embedding_config.get("base_url"):
                    collection_metadata["embedding_base_url"] = self.embedding_config.get("base_url")

            if collection_exists:
                # Get existing collection
                self._collection = self._client.get_collection(name=self.collection_name)
                self._is_new_collection = False
                logger.info(f" Get existing collection '{self.collection_name}'")
            else:
                # create new collection
                collection_metadata["created_at"] = current_time
                collection_metadata["updated_at"] = current_time
                self._collection = self._client.create_collection(
                    name=self.collection_name,
                    metadata=collection_metadata,
                )
                self._is_new_collection = True
                logger.info(f" create new collection '{self.collection_name}'")

        except ImportError:
            raise ImportError("chromadb is required. Install with: pip install chromadb")

    @property
    def is_new_collection(self) -> bool:
        """Whether it is newly created collection"""
        return self._is_new_collection

    def get_embedding_config(self) -> Dict[str, Any]:
        """get collection of embedding Configuration"""
        if not self._collection:
            return {}

        metadata = self._collection.metadata or {}
        return {
            "provider": metadata.get("embedding_provider"),
            "model": metadata.get("embedding_model"),
            "dimension": metadata.get("embedding_dimension"),
            "base_url": metadata.get("embedding_base_url"),
        }

    def get_collection_metadata(self) -> Dict[str, Any]:
        """get collection Full metadata"""
        if not self._collection:
            return {}
        return dict(self._collection.metadata or {})

    def _clean_metadatas(self, metadatas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Clean metadata to ensure compliance Chroma request"""
        cleaned_metadatas = []
        for meta in metadatas:
            cleaned = {}
            for k, v in meta.items():
                if isinstance(v, (str, int, float, bool)):
                    cleaned[k] = v
                elif isinstance(v, list):
                    cleaned[k] = json.dumps(v)
                elif v is not None:
                    cleaned[k] = str(v)
            cleaned_metadatas.append(cleaned)
        return cleaned_metadatas

    async def add_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Add document to Chroma"""
        if not ids:
            return

        cleaned_metadatas = self._clean_metadatas(metadatas)

        # Add in batches (Chroma batch limit)
        batch_size = 500
        for i in range(0, len(ids), batch_size):
            batch_ids = ids[i:i + batch_size]
            batch_embeddings = embeddings[i:i + batch_size]
            batch_documents = documents[i:i + batch_size]
            batch_metadatas = cleaned_metadatas[i:i + batch_size]

            await asyncio.to_thread(
                self._collection.add,
                ids=batch_ids,
                embeddings=batch_embeddings,
                documents=batch_documents,
                metadatas=batch_metadatas,
            )

    async def upsert_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Update or insert documents (for incremental updates)"""
        if not ids:
            return

        cleaned_metadatas = self._clean_metadatas(metadatas)

        # in batches upsert
        batch_size = 500
        for i in range(0, len(ids), batch_size):
            batch_ids = ids[i:i + batch_size]
            batch_embeddings = embeddings[i:i + batch_size]
            batch_documents = documents[i:i + batch_size]
            batch_metadatas = cleaned_metadatas[i:i + batch_size]

            await asyncio.to_thread(
                self._collection.upsert,
                ids=batch_ids,
                embeddings=batch_embeddings,
                documents=batch_documents,
                metadatas=batch_metadatas,
            )

    async def delete_by_file_path(self, file_path: str) -> int:
        """Delete all documents for the specified file"""
        if not self._collection:
            return 0

        try:
            # Query all documents of this file
            result = await asyncio.to_thread(
                self._collection.get,
                where={"file_path": file_path},
            )

            ids_to_delete = result.get("ids", [])
            if ids_to_delete:
                await asyncio.to_thread(
                    self._collection.delete,
                    ids=ids_to_delete,
                )
                logger.debug(f"Delete files '{file_path}' of {len(ids_to_delete)} documents")

            return len(ids_to_delete)
        except Exception as e:
            logger.warning(f"Failed to delete file document: {e}")
            return 0

    async def delete_by_ids(self, ids: List[str]) -> int:
        """delete specified ID Documentation"""
        if not self._collection or not ids:
            return 0

        try:
            await asyncio.to_thread(
                self._collection.delete,
                ids=ids,
            )
            return len(ids)
        except Exception as e:
            logger.warning(f"Failed to delete document: {e}")
            return 0

    async def query(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Query Chroma"""
        result = await asyncio.to_thread(
            self._collection.query,
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        return {
            "ids": result["ids"][0] if result["ids"] else [],
            "documents": result["documents"][0] if result["documents"] else [],
            "metadatas": result["metadatas"][0] if result["metadatas"] else [],
            "distances": result["distances"][0] if result["distances"] else [],
        }

    async def delete_collection(self):
        """Delete collection"""
        if self._client and self._collection:
            await asyncio.to_thread(
                self._client.delete_collection,
                name=self.collection_name,
            )
            self._collection = None

    async def get_count(self) -> int:
        """Get the number of documents"""
        if self._collection:
            return await asyncio.to_thread(self._collection.count)
        return 0

    async def get_all_file_paths(self) -> Set[str]:
        """Get all indexed file paths"""
        if not self._collection:
            return set()

        try:
            # Get metadata for all documents
            result = await asyncio.to_thread(
                self._collection.get,
                include=["metadatas"],
            )

            file_paths = set()
            for meta in result.get("metadatas", []):
                if meta and "file_path" in meta:
                    file_paths.add(meta["file_path"])

            return file_paths
        except Exception as e:
            logger.warning(f"Failed to get file path: {e}")
            return set()

    async def get_file_hashes(self) -> Dict[str, str]:
        """Get all files hash mapping {file_path: file_hash}"""
        if not self._collection:
            return {}

        try:
            result = await asyncio.to_thread(
                self._collection.get,
                include=["metadatas"],
            )

            file_hashes = {}
            for meta in result.get("metadatas", []):
                if meta:
                    file_path = meta.get("file_path")
                    file_hash = meta.get("file_hash")
                    if file_path and file_hash:
                        # There may be multiple copies of the same file chunk,hash should be the same
                        file_hashes[file_path] = file_hash

            return file_hashes
        except Exception as e:
            logger.warning(f"Get file hash failed: {e}")
            return {}

    async def update_collection_metadata(self, updates: Dict[str, Any]):
        """update collection Metadata"""
        if not self._collection:
            return

        try:
            current_metadata = dict(self._collection.metadata or {})
            current_metadata.update(updates)
            current_metadata["updated_at"] = time.time()

            # Chroma Direct update of metadata is not supported and needs to be modified collection
            # Here we use modify method
            await asyncio.to_thread(
                self._collection.modify,
                metadata=current_metadata,
            )
        except Exception as e:
            logger.warning(f"update collection Metadata failed: {e}")


class InMemoryVectorStore(VectorStore):
    """In-memory vector storage (for testing or small projects)"""

    def __init__(self, collection_name: str, embedding_config: Optional[Dict[str, Any]] = None):
        self.collection_name = collection_name
        self.embedding_config = embedding_config or {}
        self._documents: Dict[str, Dict[str, Any]] = {}
        self._metadata: Dict[str, Any] = {
            "created_at": time.time(),
            "index_version": INDEX_VERSION,
        }
        self._is_new_collection = True

    async def initialize(self, force_recreate: bool = False):
        """initialization"""
        if force_recreate:
            self._documents.clear()
            self._is_new_collection = True
        logger.info(f"InMemory vector store '{self.collection_name}' initialized")

    @property
    def is_new_collection(self) -> bool:
        return self._is_new_collection

    def get_embedding_config(self) -> Dict[str, Any]:
        return self.embedding_config

    def get_collection_metadata(self) -> Dict[str, Any]:
        return self._metadata

    async def add_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Add document"""
        for id_, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
            self._documents[id_] = {
                "embedding": emb,
                "document": doc,
                "metadata": meta,
            }
        self._is_new_collection = False

    async def upsert_documents(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ):
        """Update or insert document"""
        await self.add_documents(ids, embeddings, documents, metadatas)

    async def delete_by_file_path(self, file_path: str) -> int:
        """Delete all documents for the specified file"""
        ids_to_delete = [
            id_ for id_, data in self._documents.items()
            if data["metadata"].get("file_path") == file_path
        ]
        for id_ in ids_to_delete:
            del self._documents[id_]
        return len(ids_to_delete)

    async def delete_by_ids(self, ids: List[str]) -> int:
        """delete specified ID Documentation"""
        count = 0
        for id_ in ids:
            if id_ in self._documents:
                del self._documents[id_]
                count += 1
        return count

    async def query(
        self,
        query_embedding: List[float],
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Query (using cosine similarity)"""
        import math

        def cosine_similarity(a: List[float], b: List[float]) -> float:
            dot = sum(x * y for x, y in zip(a, b))
            norm_a = math.sqrt(sum(x * x for x in a))
            norm_b = math.sqrt(sum(x * x for x in b))
            if norm_a == 0 or norm_b == 0:
                return 0.0
            return dot / (norm_a * norm_b)

        results = []
        for id_, data in self._documents.items():
            # Apply filters
            if where:
                match = True
                for k, v in where.items():
                    if data["metadata"].get(k) != v:
                        match = False
                        break
                if not match:
                    continue

            similarity = cosine_similarity(query_embedding, data["embedding"])
            results.append({
                "id": id_,
                "document": data["document"],
                "metadata": data["metadata"],
                "distance": 1 - similarity,
            })

        results.sort(key=lambda x: x["distance"])
        results = results[:n_results]

        return {
            "ids": [r["id"] for r in results],
            "documents": [r["document"] for r in results],
            "metadatas": [r["metadata"] for r in results],
            "distances": [r["distance"] for r in results],
        }

    async def delete_collection(self):
        """Delete collection"""
        self._documents.clear()

    async def get_count(self) -> int:
        """Get the number of documents"""
        return len(self._documents)

    async def get_all_file_paths(self) -> Set[str]:
        """Get all indexed file paths"""
        return {
            data["metadata"].get("file_path")
            for data in self._documents.values()
            if data["metadata"].get("file_path")
        }

    async def get_file_hashes(self) -> Dict[str, str]:
        """Get all files hash mapping"""
        file_hashes = {}
        for data in self._documents.values():
            file_path = data["metadata"].get("file_path")
            file_hash = data["metadata"].get("file_hash")
            if file_path and file_hash:
                file_hashes[file_path] = file_hash
        return file_hashes

    async def update_collection_metadata(self, updates: Dict[str, Any]):
        """update collection Metadata"""
        self._metadata.update(updates)
        self._metadata["updated_at"] = time.time()


class CodeIndexer:
    """
    code indexer
    Chunk, embed, and index code files into vector databases

     v2.0 Improvements:
    - Automatic detection embedding Model changes and rebuilding indexes
    - Supports incremental index updates (file-based hash)
    - Support index status query
    """

    def __init__(
        self,
        collection_name: str,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStore] = None,
        splitter: Optional[CodeSplitter] = None,
        persist_directory: Optional[str] = None,
    ):
        """
        Initialize indexer

        Args:
            collection_name: Vector collection name
            embedding_service: Embed services
            vector_store: vector storage
            splitter: code chunker
            persist_directory: persistence directory
        """
        self.collection_name = collection_name
        self.embedding_service = embedding_service or EmbeddingService()
        self.splitter = splitter or CodeSplitter()
        self.persist_directory = persist_directory

        # from embedding_service Get configuration
        self.embedding_config = {
            "provider": getattr(self.embedding_service, 'provider', 'openai'),
            "model": getattr(self.embedding_service, 'model', 'text-embedding-3-small'),
            "dimension": getattr(self.embedding_service, 'dimension', 1536),
            "base_url": getattr(self.embedding_service, 'base_url', None),
        }

        # Create vector storage
        if vector_store:
            self.vector_store = vector_store
        else:
            try:
                self.vector_store = ChromaVectorStore(
                    collection_name=collection_name,
                    persist_directory=persist_directory,
                    embedding_config=self.embedding_config,
                )
            except ImportError:
                logger.warning("Chroma not available, using in-memory store")
                self.vector_store = InMemoryVectorStore(
                    collection_name=collection_name,
                    embedding_config=self.embedding_config,
                )

        self._initialized = False
        self._needs_rebuild = False
        self._rebuild_reason = ""

    @staticmethod
    def _read_file_sync(file_path: str) -> str:
        """
        Read file contents synchronously (for asyncio.to_thread packaging)

        Args:
            file_path: file path

        Returns:
            File content
        """
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    async def initialize(self, force_rebuild: bool = False) -> Tuple[bool, str]:
        """
        Initialize the indexer and detect whether the index needs to be rebuilt

        Args:
            force_rebuild: Whether to force rebuild

        Returns:
            (needs_rebuild, reason) - Whether reconstruction is needed and why
        """
        if self._initialized and not force_rebuild:
            return self._needs_rebuild, self._rebuild_reason

        # Initialize first vector_store(Does not force a rebuild, just gets the existing collection)
        await self.vector_store.initialize(force_recreate=False)

        # Check if rebuild is needed
        self._needs_rebuild, self._rebuild_reason = await self._check_rebuild_needed()

        if force_rebuild:
            self._needs_rebuild = True
            self._rebuild_reason = "User forced rebuild"

        # If rebuilding is required, reinitialize vector_store(forced rebuild)
        if self._needs_rebuild:
            logger.info(f" Need to rebuild index: {self._rebuild_reason}")
            await self.vector_store.initialize(force_recreate=True)

        self._initialized = True
        return self._needs_rebuild, self._rebuild_reason

    async def _check_rebuild_needed(self) -> Tuple[bool, str]:
        """
        Check if the index needs to be rebuilt

        Returns:
            (needs_rebuild, reason)
        """
        # if it is new collection, no need to rebuild (because it is originally empty)
        if hasattr(self.vector_store, 'is_new_collection') and self.vector_store.is_new_collection:
            return False, ""

        # Get existing collection configuration
        stored_config = self.vector_store.get_embedding_config()
        stored_metadata = self.vector_store.get_collection_metadata()

        # Check index version
        stored_version = stored_metadata.get("index_version", "1.0")
        if stored_version != INDEX_VERSION:
            return True, f"Index version changes: {stored_version} -> {INDEX_VERSION}"

        # Check embedding provider
        stored_provider = stored_config.get("provider")
        current_provider = self.embedding_config.get("provider")
        if stored_provider and current_provider and stored_provider != current_provider:
            return True, f"Embedding Provider change: {stored_provider} -> {current_provider}"

        # Check embedding model
        stored_model = stored_config.get("model")
        current_model = self.embedding_config.get("model")
        if stored_model and current_model and stored_model != current_model:
            return True, f"Embedding Model changes: {stored_model} -> {current_model}"

        # Check dimensions
        stored_dimension = stored_config.get("dimension")
        current_dimension = self.embedding_config.get("dimension")
        if stored_dimension and current_dimension and stored_dimension != current_dimension:
            return True, f"Embedding Dimension changes: {stored_dimension} -> {current_dimension}"

        return False, ""

    async def get_index_status(self) -> IndexStatus:
        """Get index status"""
        await self.initialize()

        metadata = self.vector_store.get_collection_metadata()
        embedding_config = self.vector_store.get_embedding_config()
        chunk_count = await self.vector_store.get_count()
        file_paths = await self.vector_store.get_all_file_paths()

        return IndexStatus(
            collection_name=self.collection_name,
            exists=chunk_count > 0,
            index_version=metadata.get("index_version", ""),
            chunk_count=chunk_count,
            file_count=len(file_paths),
            created_at=metadata.get("created_at", 0),
            updated_at=metadata.get("updated_at", 0),
            embedding_provider=embedding_config.get("provider", ""),
            embedding_model=embedding_config.get("model", ""),
            embedding_dimension=embedding_config.get("dimension", 0),
            project_hash=metadata.get("project_hash", ""),
        )

    async def smart_index_directory(
        self,
        directory: str,
        exclude_patterns: Optional[List[str]] = None,
        include_patterns: Optional[List[str]] = None,
        update_mode: IndexUpdateMode = IndexUpdateMode.SMART,
        progress_callback: Optional[Callable[[IndexingProgress], None]] = None,
        embedding_progress_callback: Optional[Callable[[int, int], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> AsyncGenerator[IndexingProgress, None]:
        """
        Smart index directory

        Args:
            directory: directory path
            exclude_patterns: exclude pattern
            include_patterns: Contains patterns ( Used to limit indexing to only specified files)
            update_mode: update mode
            progress_callback: Progress callback
            embedding_progress_callback: Embed progress callback, receive (processed, total) parameters
            cancel_check: Cancel the check function and return True Indicates that it should be canceled

        Yields:
            Index progress
        """
        # Initialize and check if rebuilding is needed
        needs_rebuild, rebuild_reason = await self.initialize()

        progress = IndexingProgress()
        exclude_patterns = exclude_patterns or []

        # Determine the actual update pattern
        if update_mode == IndexUpdateMode.SMART:
            if needs_rebuild:
                actual_mode = IndexUpdateMode.FULL
                logger.info(f" Smart mode: Choose full rebuild (Reason: {rebuild_reason})")
            else:
                actual_mode = IndexUpdateMode.INCREMENTAL
                logger.info(" Smart mode: Select incremental updates")
        else:
            actual_mode = update_mode

        progress.update_mode = actual_mode.value

        if actual_mode == IndexUpdateMode.FULL:
            # Full reconstruction
            async for p in self._full_index(directory, exclude_patterns, include_patterns, progress, progress_callback, embedding_progress_callback, cancel_check):
                yield p
        else:
            # incremental update
            async for p in self._incremental_index(directory, exclude_patterns, include_patterns, progress, progress_callback, embedding_progress_callback, cancel_check):
                yield p

    async def _full_index(
        self,
        directory: str,
        exclude_patterns: List[str],
        include_patterns: Optional[List[str]],
        progress: IndexingProgress,
        progress_callback: Optional[Callable[[IndexingProgress], None]],
        embedding_progress_callback: Optional[Callable[[int, int], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> AsyncGenerator[IndexingProgress, None]:
        """full index"""
        logger.info(" Start full index...")

        # Collect documents
        files = self._collect_files(directory, exclude_patterns, include_patterns)
        progress.total_files = len(files)

        logger.info(f" discover {len(files)} files to be indexed")
        yield progress

        all_chunks: List[CodeChunk] = []
        file_hashes: Dict[str, str] = {}

        # Process files in chunks
        for file_path in files:
            progress.current_file = file_path

            try:
                relative_path = os.path.relpath(file_path, directory)

                # Read files asynchronously to avoid blocking the event loop
                content = await asyncio.to_thread(
                    self._read_file_sync, file_path
                )

                if not content.strip():
                    progress.processed_files += 1
                    progress.skipped_files += 1
                    continue

                # calculation file hash
                file_hash = hashlib.md5(content.encode()).hexdigest()
                file_hashes[relative_path] = file_hash

                # Limit file size
                if len(content) > 500000:
                    content = content[:500000]

                # Asynchronous chunking to avoid Tree-sitter Parsing a blocking event loop
                chunks = await self.splitter.split_file_async(content, relative_path)

                # for each chunk add file_hash
                for chunk in chunks:
                    chunk.metadata["file_hash"] = file_hash

                all_chunks.extend(chunks)

                progress.processed_files += 1
                progress.added_files += 1
                progress.total_chunks = len(all_chunks)

                if progress_callback:
                    progress_callback(progress)
                yield progress

            except Exception as e:
                logger.warning(f"Processing file failed {file_path}: {e}")
                progress.errors.append(f"{file_path}: {str(e)}")
                progress.processed_files += 1

        logger.info(f" Created {len(all_chunks)} code blocks")

        # Batch embedding and indexing
        if all_chunks:
            #  Send embedding vector generation status
            progress.status_message = f" generate {len(all_chunks)} embedding vector of code blocks..."
            yield progress

            await self._index_chunks(all_chunks, progress, use_upsert=False, embedding_progress_callback=embedding_progress_callback, cancel_check=cancel_check)

        # update collection Metadata
        project_hash = hashlib.md5(json.dumps(sorted(file_hashes.items())).encode()).hexdigest()
        await self.vector_store.update_collection_metadata({
            "project_hash": project_hash,
            "file_count": len(file_hashes),
        })

        progress.indexed_chunks = len(all_chunks)
        logger.info(f" Full index completed: {progress.added_files} files, {len(all_chunks)} code blocks")
        yield progress

    async def _incremental_index(
        self,
        directory: str,
        exclude_patterns: List[str],
        include_patterns: Optional[List[str]],
        progress: IndexingProgress,
        progress_callback: Optional[Callable[[IndexingProgress], None]],
        embedding_progress_callback: Optional[Callable[[int, int], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> AsyncGenerator[IndexingProgress, None]:
        """incremental index"""
        logger.info(" Start incremental indexing...")

        # Get indexed files hash
        indexed_file_hashes = await self.vector_store.get_file_hashes()
        indexed_files = set(indexed_file_hashes.keys())

        logger.debug(f" Number of indexed files: {len(indexed_files)}, file_hashes: {list(indexed_file_hashes.keys())[:5]}...")

        # Collect current files
        current_files = self._collect_files(directory, exclude_patterns, include_patterns)
        current_file_map: Dict[str, str] = {}  # relative_path -> absolute_path

        for file_path in current_files:
            relative_path = os.path.relpath(file_path, directory)
            current_file_map[relative_path] = file_path

        current_file_set = set(current_file_map.keys())

        logger.debug(f" Current number of files: {len(current_file_set)}, Example: {list(current_file_set)[:5]}...")

        # Calculate difference
        files_to_add = current_file_set - indexed_files
        files_to_delete = indexed_files - current_file_set
        files_to_check = current_file_set & indexed_files

        logger.debug(f" Difference analysis: intersection={len(files_to_check)}, Add candidate={len(files_to_add)}, delete candidate={len(files_to_delete)}")

        # Check for files that need updating (hash change)
        files_to_update: Set[str] = set()
        for relative_path in files_to_check:
            file_path = current_file_map[relative_path]
            try:
                # Read files asynchronously to avoid blocking the event loop
                content = await asyncio.to_thread(
                    self._read_file_sync, file_path
                )
                current_hash = hashlib.md5(content.encode()).hexdigest()
                if current_hash != indexed_file_hashes.get(relative_path):
                    files_to_update.add(relative_path)
            except Exception:
                files_to_update.add(relative_path)

        total_operations = len(files_to_add) + len(files_to_delete) + len(files_to_update)
        progress.total_files = total_operations

        logger.info(f" incremental update: New {len(files_to_add)}, Delete {len(files_to_delete)}, update {len(files_to_update)}")
        yield progress

        # Delete removed files
        for relative_path in files_to_delete:
            progress.current_file = f"Delete: {relative_path}"
            deleted_count = await self.vector_store.delete_by_file_path(relative_path)
            progress.deleted_files += 1
            progress.processed_files += 1
            logger.debug(f"understandable contextual format Delete files '{relative_path}' of {deleted_count} code blocks")

            if progress_callback:
                progress_callback(progress)
            yield progress

        # Handle new and updated files
        files_to_process = files_to_add | files_to_update
        all_chunks: List[CodeChunk] = []
        file_hashes: Dict[str, str] = dict(indexed_file_hashes)

        for relative_path in files_to_process:
            file_path = current_file_map[relative_path]
            progress.current_file = relative_path
            is_update = relative_path in files_to_update

            try:
                # Read files asynchronously to avoid blocking the event loop
                content = await asyncio.to_thread(
                    self._read_file_sync, file_path
                )

                if not content.strip():
                    progress.processed_files += 1
                    progress.skipped_files += 1
                    continue

                # If it is an update, delete the old one first
                if is_update:
                    await self.vector_store.delete_by_file_path(relative_path)

                # calculation file hash
                file_hash = hashlib.md5(content.encode()).hexdigest()
                file_hashes[relative_path] = file_hash

                # Limit file size
                if len(content) > 500000:
                    content = content[:500000]

                # Asynchronous chunking to avoid Tree-sitter Parsing a blocking event loop
                chunks = await self.splitter.split_file_async(content, relative_path)

                # for each chunk add file_hash
                for chunk in chunks:
                    chunk.metadata["file_hash"] = file_hash

                all_chunks.extend(chunks)

                progress.processed_files += 1
                if is_update:
                    progress.updated_files += 1
                else:
                    progress.added_files += 1
                progress.total_chunks += len(chunks)

                if progress_callback:
                    progress_callback(progress)
                yield progress

            except Exception as e:
                logger.warning(f"Processing file failed {file_path}: {e}")
                progress.errors.append(f"{file_path}: {str(e)}")
                progress.processed_files += 1

        # Batch embed and index new code blocks
        if all_chunks:
            #  Send embedding vector generation status
            progress.status_message = f" generate {len(all_chunks)} embedding vector of code blocks..."
            yield progress

            await self._index_chunks(all_chunks, progress, use_upsert=True, embedding_progress_callback=embedding_progress_callback, cancel_check=cancel_check)

        # update collection Metadata
        # Remove deleted files hash
        for relative_path in files_to_delete:
            file_hashes.pop(relative_path, None)

        project_hash = hashlib.md5(json.dumps(sorted(file_hashes.items())).encode()).hexdigest()
        await self.vector_store.update_collection_metadata({
            "project_hash": project_hash,
            "file_count": len(file_hashes),
        })

        progress.indexed_chunks = len(all_chunks)
        logger.info(
            f" Incremental indexing completed: New {progress.added_files}, "
            f"update {progress.updated_files}, Delete {progress.deleted_files}"
        )
        yield progress

    # keep original index_directory method as compatible with
    async def index_directory(
        self,
        directory: str,
        exclude_patterns: Optional[List[str]] = None,
        include_patterns: Optional[List[str]] = None,
        progress_callback: Optional[Callable[[IndexingProgress], None]] = None,
    ) -> AsyncGenerator[IndexingProgress, None]:
        """
        Index directory (using smart mode)

        Args:
            directory: directory path
            exclude_patterns: exclude pattern
            include_patterns: include pattern
            progress_callback: Progress callback

        Yields:
            Index progress
        """
        async for progress in self.smart_index_directory(
            directory=directory,
            exclude_patterns=exclude_patterns,
            include_patterns=include_patterns,
            update_mode=IndexUpdateMode.SMART,
            progress_callback=progress_callback,
        ):
            yield progress

    async def index_files(
        self,
        files: List[Dict[str, str]],
        base_path: str = "",
        progress_callback: Optional[Callable[[IndexingProgress], None]] = None,
    ) -> AsyncGenerator[IndexingProgress, None]:
        """
        Index file list

        Args:
            files: file list [{"path": "...", "content": "..."}]
            base_path: base path
            progress_callback: Progress callback

        Yields:
            Index progress
        """
        await self.initialize()

        progress = IndexingProgress()
        progress.total_files = len(files)

        all_chunks: List[CodeChunk] = []

        for file_info in files:
            file_path = file_info.get("path", "")
            content = file_info.get("content", "")

            progress.current_file = file_path

            try:
                if not content.strip():
                    progress.processed_files += 1
                    progress.skipped_files += 1
                    continue

                # calculation file hash
                file_hash = hashlib.md5(content.encode()).hexdigest()

                # Limit file size
                if len(content) > 500000:
                    content = content[:500000]

                # Chunking
                chunks = self.splitter.split_file(content, file_path)

                # for each chunk add file_hash
                for chunk in chunks:
                    chunk.metadata["file_hash"] = file_hash

                all_chunks.extend(chunks)

                progress.processed_files += 1
                progress.added_files += 1
                progress.total_chunks = len(all_chunks)

                if progress_callback:
                    progress_callback(progress)
                yield progress

            except Exception as e:
                logger.warning(f"Processing file failed {file_path}: {e}")
                progress.errors.append(f"{file_path}: {str(e)}")
                progress.processed_files += 1

        # Batch embedding and indexing
        if all_chunks:
            await self._index_chunks(all_chunks, progress, use_upsert=True)

        progress.indexed_chunks = len(all_chunks)
        yield progress

    async def _index_chunks(
        self,
        chunks: List[CodeChunk],
        progress: IndexingProgress,
        use_upsert: bool = False,
        embedding_progress_callback: Optional[Callable[[int, int], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
    ):
        """index code block

        Args:
            chunks: code block list
            progress: index progress object
            use_upsert: Whether to use upsert(incremental update)
            embedding_progress_callback: Embed progress callback
            cancel_check: Cancel the check function and return True Indicates that it should be canceled
        """
        if not chunks:
            return

        # Deduplication: Make sure there are no duplicates ID
        seen_ids: Set[str] = set()
        unique_chunks: List[CodeChunk] = []
        for chunk in chunks:
            if chunk.id not in seen_ids:
                seen_ids.add(chunk.id)
                unique_chunks.append(chunk)
            else:
                logger.warning(f"skip repeat ID code block: {chunk.id} ({chunk.file_path}:{chunk.line_start})")

        if len(unique_chunks) < len(chunks):
            logger.info(f" Remove duplicates: {len(chunks)} -> {len(unique_chunks)} code blocks")

        chunks = unique_chunks

        # Prepare to embed text
        texts = [chunk.to_embedding_text() for chunk in chunks]

        logger.info(f" generate {len(texts)} embedding vector of code blocks...")

        # Batch embedding (with progress callbacks and cancellation checks)
        embeddings = await self.embedding_service.embed_batch(
            texts,
            batch_size=getattr(self.embedding_service, 'batch_size', 100),
            progress_callback=embedding_progress_callback,
            cancel_check=cancel_check,
        )

        # Prepare metadata
        ids = [chunk.id for chunk in chunks]
        documents = [chunk.content for chunk in chunks]
        metadatas = [chunk.to_dict() for chunk in chunks]

        # Add to vector storage
        logger.info(f" add {len(chunks)} code blocks to vector storage...")

        if use_upsert:
            await self.vector_store.upsert_documents(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
        else:
            await self.vector_store.add_documents(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )

        logger.info(f" Index {len(chunks)} code blocks successfully")

    def _collect_files(
        self,
        directory: str,
        exclude_patterns: List[str],
        include_patterns: Optional[List[str]],
    ) -> List[str]:
        """Collect files that need to be indexed"""
        import fnmatch

        files = []

        for root, dirs, filenames in os.walk(directory):
            # Filter directory
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

            for filename in filenames:
                # Check extension
                ext = os.path.splitext(filename)[1].lower()
                if ext not in TEXT_EXTENSIONS:
                    continue

                # Check exclude files
                if filename in EXCLUDE_FILES:
                    continue

                file_path = os.path.join(root, filename)
                relative_path = os.path.relpath(file_path, directory)

                # Check exclusion patterns
                excluded = False
                for pattern in exclude_patterns:
                    if fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(filename, pattern):
                        excluded = True
                        break

                if excluded:
                    continue

                # Check for include patterns
                if include_patterns:
                    included = False
                    for pattern in include_patterns:
                        if fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(filename, pattern):
                            included = True
                            break
                    if not included:
                        continue

                files.append(file_path)

        return files

    async def get_chunk_count(self) -> int:
        """Get the number of indexed code blocks"""
        await self.initialize()
        return await self.vector_store.get_count()

    async def clear(self):
        """Clear index"""
        await self.initialize()
        await self.vector_store.delete_collection()
        self._initialized = False

    async def delete_file(self, file_path: str) -> int:
        """
        Delete the index of the specified file

        Args:
            file_path: file path

        Returns:
            Number of code blocks removed
        """
        await self.initialize()
        return await self.vector_store.delete_by_file_path(file_path)

    async def rebuild(self, directory: str, **kwargs) -> AsyncGenerator[IndexingProgress, None]:
        """
        Force index rebuild

        Args:
            directory: directory path
            **kwargs: passed to smart_index_directory Other parameters of

        Yields:
            Index progress
        """
        # force reinitialization
        self._initialized = False
        await self.initialize(force_rebuild=True)

        async for progress in self.smart_index_directory(
            directory=directory,
            update_mode=IndexUpdateMode.FULL,
            **kwargs,
        ):
            yield progress


