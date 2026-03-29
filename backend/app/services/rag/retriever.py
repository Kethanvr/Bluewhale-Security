"""
code retriever
Supports semantic retrieval and hybrid retrieval
"""

import re
import asyncio
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from .embeddings import EmbeddingService
from .indexer import VectorStore, ChromaVectorStore, InMemoryVectorStore
from .splitter import CodeChunk, ChunkType

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """Search results"""
    chunk_id: str
    content: str
    file_path: str
    language: str
    chunk_type: str
    line_start: int
    line_end: int
    score: float  # similarity score (0-1, The higher the number, the more similar it is.)
    
    # optional metadata
    name: Optional[str] = None
    parent_name: Optional[str] = None
    signature: Optional[str] = None
    security_indicators: List[str] = field(default_factory=list)
    
    # raw metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "content": self.content,
            "file_path": self.file_path,
            "language": self.language,
            "chunk_type": self.chunk_type,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "score": self.score,
            "name": self.name,
            "parent_name": self.parent_name,
            "signature": self.signature,
            "security_indicators": self.security_indicators,
        }
    
    def to_context_string(self, include_metadata: bool = True) -> str:
        """Convert to context string (for LLM input)"""
        parts = []
        
        if include_metadata:
            header = f"File: {self.file_path}"
            if self.line_start and self.line_end:
                header += f" (lines {self.line_start}-{self.line_end})"
            if self.name:
                header += f"\n{self.chunk_type.title()}: {self.name}"
            if self.parent_name:
                header += f" in {self.parent_name}"
            parts.append(header)
        
        parts.append(f"```{self.language}\n{self.content}\n```")
        
        return "\n".join(parts)


class CodeRetriever:
    """
    code retriever
    Supports semantic retrieval, keyword retrieval and hybrid retrieval

     Automatically compatible with vectors of different dimensions:
    - Automatically detect when querying collection of embedding Configuration
    - Dynamically create corresponding embedding service
    """

    def __init__(
        self,
        collection_name: str,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStore] = None,
        persist_directory: Optional[str] = None,
        api_key: Optional[str] = None,  #  New: for dynamic creation embedding service
    ):
        """
        Initialize retriever

        Args:
            collection_name: Vector collection name
            embedding_service: Embed service (optional, will be based on collection Configuration automatically created)
            vector_store: vector storage
            persist_directory: persistence directory
            api_key: API Key(for dynamically creating embedding service)
        """
        self.collection_name = collection_name
        self._provided_embedding_service = embedding_service  # User provided embedding service
        self.embedding_service = embedding_service  # actually used embedding service
        self._api_key = api_key

        # Create vector storage
        if vector_store:
            self.vector_store = vector_store
        else:
            try:
                self.vector_store = ChromaVectorStore(
                    collection_name=collection_name,
                    persist_directory=persist_directory,
                )
            except ImportError:
                logger.warning("Chroma not available, using in-memory store")
                self.vector_store = InMemoryVectorStore(collection_name=collection_name)

        self._initialized = False

    async def initialize(self):
        """Initialize the retriever, automatically detect and adapt collection of embedding Configuration"""
        if self._initialized:
            return

        await self.vector_store.initialize()

        #  Automatic detection collection of embedding Configuration
        if hasattr(self.vector_store, 'get_embedding_config'):
            stored_config = self.vector_store.get_embedding_config()
            stored_provider = stored_config.get("provider")
            stored_model = stored_config.get("model")
            stored_dimension = stored_config.get("dimension")
            stored_base_url = stored_config.get("base_url")

            #  If there is no stored configuration (old collection), try to infer by dimension
            if not stored_provider or not stored_model:
                inferred = await self._infer_embedding_config_from_dimension()
                if inferred:
                    stored_provider = inferred.get("provider")
                    stored_model = inferred.get("model")
                    stored_dimension = inferred.get("dimension")
                    logger.info(f" Inference from vector dimensions embedding Configuration: {stored_provider}/{stored_model}")

            if stored_provider and stored_model:
                # Check if you need to use a different embedding service
                current_provider = getattr(self.embedding_service, 'provider', None) if self.embedding_service else None
                current_model = getattr(self.embedding_service, 'model', None) if self.embedding_service else None

                if current_provider != stored_provider or current_model != stored_model:
                    logger.info(
                        f" Collection used embedding Configuration is different from current: "
                        f"{stored_provider}/{stored_model} (Dimensions: {stored_dimension}) vs "
                        f"{current_provider}/{current_model}"
                    )
                    logger.info(f" automatically switch to collection of embedding Configuration")

                    # Dynamically create corresponding embedding service
                    api_key = self._api_key
                    if not api_key and self._provided_embedding_service:
                        api_key = getattr(self._provided_embedding_service, 'api_key', None)

                    self.embedding_service = EmbeddingService(
                        provider=stored_provider,
                        model=stored_model,
                        api_key=api_key,
                        base_url=stored_base_url,
                    )
                    logger.info(f" Switched to: {stored_provider}/{stored_model}")

        # if still no embedding service, create the default
        if not self.embedding_service:
            self.embedding_service = EmbeddingService()

        self._initialized = True

    async def _infer_embedding_config_from_dimension(self) -> Optional[Dict[str, Any]]:
        """
         Inference from vector dimensions embedding configuration (for handling old collection)

        Returns:
            inferred embedding Configuration, returned if it cannot be inferred None
        """
        try:
            # Get a sample vector to check dimensions
            if hasattr(self.vector_store, '_collection') and self.vector_store._collection:
                count = await self.vector_store.get_count()
                if count > 0:
                    sample = await asyncio.to_thread(
                        self.vector_store._collection.peek,
                        limit=1
                    )
                    embeddings = sample.get("embeddings")
                    if embeddings is not None and len(embeddings) > 0:
                        dim = len(embeddings[0])

                        #  Infer models based on dimensions (prefer commonly used models)
                        dimension_mapping = {
                            # OpenAI Series
                            1536: {"provider": "openai", "model": "text-embedding-3-small", "dimension": 1536},
                            3072: {"provider": "openai", "model": "text-embedding-3-large", "dimension": 3072},

                            # HuggingFace Series
                            1024: {"provider": "huggingface", "model": "BAAI/bge-m3", "dimension": 1024},
                            384: {"provider": "huggingface", "model": "sentence-transformers/all-MiniLM-L6-v2", "dimension": 384},

                            # Ollama Series
                            768: {"provider": "ollama", "model": "nomic-embed-text", "dimension": 768},

                            # Jina Series
                            512: {"provider": "jina", "model": "jina-embeddings-v2-small-en", "dimension": 512},

                            # Cohere Series
                            # 1024 has been HuggingFace occupied,Cohere When the dimensions are the same, it will be used by default HuggingFace
                        }

                        inferred = dimension_mapping.get(dim)
                        if inferred:
                            logger.info(f" Vector dimension detected {dim}, inferred as: {inferred['provider']}/{inferred['model']}")
                        return inferred
        except Exception as e:
            logger.warning(f"cannot be inferred embedding Configuration: {e}")

        return None

    def get_collection_embedding_config(self) -> Dict[str, Any]:
        """
        get collection stored embedding Configuration

        Returns:
            contains provider, model, dimension, base_url dictionary
        """
        if hasattr(self.vector_store, 'get_embedding_config'):
            return self.vector_store.get_embedding_config()
        return {}
    
    async def retrieve(
        self,
        query: str,
        top_k: int = 10,
        filter_file_path: Optional[str] = None,
        filter_language: Optional[str] = None,
        filter_chunk_type: Optional[str] = None,
        min_score: float = 0.0,
    ) -> List[RetrievalResult]:
        """
        Semantic retrieval
        
        Args:
            query: Query text
            top_k: Return quantity
            filter_file_path: File path filtering
            filter_language: Language filter
            filter_chunk_type: Block type filtering
            min_score: Minimum similarity score
            
        Returns:
            Search result list
        """
        await self.initialize()
        
        # Generate query embedding
        query_embedding = await self.embedding_service.embed(query)
        
        # Build filter conditions
        where = {}
        if filter_file_path:
            where["file_path"] = filter_file_path
        if filter_language:
            where["language"] = filter_language
        if filter_chunk_type:
            where["chunk_type"] = filter_chunk_type
        
        # Query vector storage
        raw_results = await self.vector_store.query(
            query_embedding=query_embedding,
            n_results=top_k * 2,  # Check more and filter later
            where=where if where else None,
        )
        
        # Conversion result
        results = []
        for i, (id_, doc, meta, dist) in enumerate(zip(
            raw_results["ids"],
            raw_results["documents"],
            raw_results["metadatas"],
            raw_results["distances"],
        )):
            # Convert distance to similarity score (cosine distance)
            score = 1 - dist
            
            if score < min_score:
                continue
            
            # Parse security indicators (may be JSON string)
            security_indicators = meta.get("security_indicators", [])
            if isinstance(security_indicators, str):
                try:
                    import json
                    security_indicators = json.loads(security_indicators)
                except:
                    security_indicators = []
            
            result = RetrievalResult(
                chunk_id=id_,
                content=doc,
                file_path=meta.get("file_path", ""),
                language=meta.get("language", "text"),
                chunk_type=meta.get("chunk_type", "unknown"),
                line_start=meta.get("line_start", 0),
                line_end=meta.get("line_end", 0),
                score=score,
                name=meta.get("name"),
                parent_name=meta.get("parent_name"),
                signature=meta.get("signature"),
                security_indicators=security_indicators,
                metadata=meta,
            )
            results.append(result)
        
        # Sort by score and intercept
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    async def retrieve_by_file(
        self,
        file_path: str,
        top_k: int = 50,
    ) -> List[RetrievalResult]:
        """
        Search by file path
        
        Args:
            file_path: file path
            top_k: Return quantity
            
        Returns:
            All code blocks in this file
        """
        await self.initialize()
        
        # Use a generic query
        query_embedding = await self.embedding_service.embed(f"code in {file_path}")
        
        raw_results = await self.vector_store.query(
            query_embedding=query_embedding,
            n_results=top_k,
            where={"file_path": file_path},
        )
        
        results = []
        for id_, doc, meta, dist in zip(
            raw_results["ids"],
            raw_results["documents"],
            raw_results["metadatas"],
            raw_results["distances"],
        ):
            result = RetrievalResult(
                chunk_id=id_,
                content=doc,
                file_path=meta.get("file_path", ""),
                language=meta.get("language", "text"),
                chunk_type=meta.get("chunk_type", "unknown"),
                line_start=meta.get("line_start", 0),
                line_end=meta.get("line_end", 0),
                score=1 - dist,
                name=meta.get("name"),
                parent_name=meta.get("parent_name"),
                metadata=meta,
            )
            results.append(result)
        
        # Sort by line number
        results.sort(key=lambda x: x.line_start)
        return results
    
    async def retrieve_security_related(
        self,
        vulnerability_type: Optional[str] = None,
        top_k: int = 20,
    ) -> List[RetrievalResult]:
        """
        Retrieve security-related codes
        
        Args:
            vulnerability_type: Vulnerability type (e.g. sql_injection, xss etc.)
            top_k: Return quantity
            
        Returns:
            Security related code blocks
        """
        # Build queries based on vulnerability types
        security_queries = {
            "sql_injection": "SQL query execute database user input",
            "xss": "HTML render user input innerHTML template",
            "command_injection": "system exec command shell subprocess",
            "path_traversal": "file path read open user input",
            "ssrf": "HTTP request URL user input fetch",
            "deserialization": "deserialize pickle yaml load object",
            "auth_bypass": "authentication login password token session",
            "hardcoded_secret": "password secret key token credential",
        }
        
        if vulnerability_type and vulnerability_type in security_queries:
            query = security_queries[vulnerability_type]
        else:
            query = "security vulnerability dangerous function user input"
        
        return await self.retrieve(query, top_k=top_k)
    
    async def retrieve_function_context(
        self,
        function_name: str,
        file_path: Optional[str] = None,
        include_callers: bool = True,
        include_callees: bool = True,
        top_k: int = 10,
    ) -> Dict[str, List[RetrievalResult]]:
        """
        Retrieve function context
        
        Args:
            function_name: function name
            file_path: File path (optional)
            include_callers: Whether to include the caller
            include_callees: Whether to include the callee
            top_k: Return quantity per category
            
        Returns:
            A dictionary containing function definitions, callers, and callees
        """
        context = {
            "definition": [],
            "callers": [],
            "callees": [],
        }
        
        # Find function definition
        definition_query = f"function definition {function_name}"
        definitions = await self.retrieve(
            definition_query,
            top_k=5,
            filter_file_path=file_path,
        )
        
        # Filter out the true definition
        for result in definitions:
            if result.name == function_name or function_name in (result.content or ""):
                context["definition"].append(result)
        
        if include_callers:
            # Find the code that calls this function
            caller_query = f"calls {function_name} invoke {function_name}"
            callers = await self.retrieve(caller_query, top_k=top_k)
            
            for result in callers:
                # Check whether this function is actually called
                if re.search(rf'\b{re.escape(function_name)}\s*\(', result.content):
                    if result not in context["definition"]:
                        context["callers"].append(result)
        
        if include_callees and context["definition"]:
            # Extract other functions called from the function definition
            for definition in context["definition"]:
                calls = re.findall(r'\b(\w+)\s*\(', definition.content)
                unique_calls = list(set(calls))[:5]  # limited quantity
                
                for call in unique_calls:
                    if call == function_name:
                        continue
                    callees = await self.retrieve(
                        f"function {call} definition",
                        top_k=2,
                    )
                    context["callees"].extend(callees)
        
        return context
    
    async def retrieve_similar_code(
        self,
        code_snippet: str,
        top_k: int = 5,
        exclude_file: Optional[str] = None,
    ) -> List[RetrievalResult]:
        """
        Retrieve similar codes
        
        Args:
            code_snippet: code snippet
            top_k: Return quantity
            exclude_file: Excluded files
            
        Returns:
            Similar code list
        """
        results = await self.retrieve(
            f"similar code: {code_snippet}",
            top_k=top_k * 2,
        )
        
        if exclude_file:
            results = [r for r in results if r.file_path != exclude_file]
        
        return results[:top_k]
    
    async def hybrid_retrieve(
        self,
        query: str,
        keywords: Optional[List[str]] = None,
        top_k: int = 10,
        semantic_weight: float = 0.7,
    ) -> List[RetrievalResult]:
        """
        Hybrid retrieval (semantic + keyword)
        
        Args:
            query: Query text
            keywords: additional keywords
            top_k: Return quantity
            semantic_weight: Semantic retrieval weight
            
        Returns:
            Search result list
        """
        # Semantic retrieval
        semantic_results = await self.retrieve(query, top_k=top_k * 2)
        
        # If there are keywords, perform keyword filtering/Enhance
        if keywords:
            keyword_pattern = '|'.join(re.escape(kw) for kw in keywords)
            
            enhanced_results = []
            for result in semantic_results:
                # Calculate keyword matching
                matches = len(re.findall(keyword_pattern, result.content, re.IGNORECASE))
                keyword_score = min(1.0, matches / len(keywords))
                
                # mixed fraction
                hybrid_score = (
                    semantic_weight * result.score +
                    (1 - semantic_weight) * keyword_score
                )
                
                result.score = hybrid_score
                enhanced_results.append(result)
            
            enhanced_results.sort(key=lambda x: x.score, reverse=True)
            return enhanced_results[:top_k]
        
        return semantic_results[:top_k]
    
    def format_results_for_llm(
        self,
        results: List[RetrievalResult],
        max_tokens: int = 4000,
        include_metadata: bool = True,
    ) -> str:
        """
        Format the search results as LLM input
        
        Args:
            results: Search results
            max_tokens: maximum Token number
            include_metadata: Whether to include metadata
            
        Returns:
            formatted string
        """
        if not results:
            return "No relevant code found."
        
        parts = []
        total_tokens = 0
        
        for i, result in enumerate(results):
            context = result.to_context_string(include_metadata=include_metadata)
            estimated_tokens = len(context) // 4
            
            if total_tokens + estimated_tokens > max_tokens:
                break
            
            parts.append(f"### Code Block {i + 1} (Score: {result.score:.2f})\n{context}")
            total_tokens += estimated_tokens
        
        return "\n\n".join(parts)

