"""
BlueWhale Agent core module

containsAgentBasic components of the system:
- state: enhancedAgentStatus management
- registry: AgentRegistry and updatesAgenttree management
- message: Agentcommunication mechanism
- executor: DynamicAgenttree executor
- persistence: Agentstate persistence
- errors: error hierarchy
- retry: Retry mechanism
- circuit_breaker: fuse
- context: Execution context and correlationID
- logging: Structured log
- validation: Input validation
- rate_limiter: rate limit
- fallback: Graceful downgrade
"""

from .state import AgentState, AgentStatus
from .registry import AgentRegistry, agent_registry
from .message import AgentMessage, MessageType, MessagePriority, MessageBus, message_bus
from .executor import (
    DynamicAgentExecutor,
    SubAgentExecutor,
    ExecutionTask,
    ExecutionResult,
    ExecutionMode,
)
from .persistence import (
    AgentStatePersistence,
    CheckpointManager,
    agent_persistence,
    checkpoint_manager,
)
from .graph_controller import (
    AgentGraphController,
    agent_graph_controller,
    stop_agent,
    stop_all_agents,
    send_user_message,
    get_agent_graph,
    check_active_agents,
    collect_all_findings,
    cleanup_graph,
)

# New production-grade modules
from .errors import (
    AgentError,
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMConnectionError,
    LLMAuthenticationError,
    LLMContentFilterError,
    LLMContextLengthError,
    LLMInvalidResponseError,
    ToolError,
    ToolExecutionError,
    ToolTimeoutError,
    ToolNotFoundError,
    ExternalToolError,
    AgentCancelledError,
    AgentTimeoutError,
    AgentIterationLimitError,
    StateRecoveryError,
    InvalidStateTransitionError,
    CircuitOpenError,
    ValidationError,
    InputValidationError,
    PathTraversalError,
    ErrorContext,
    ErrorSeverity,
    RecoveryStrategy,
    is_recoverable,
    get_retry_after,
    get_recovery_strategy,
    wrap_exception,
)

from .retry import (
    RetryConfig,
    RetryResult,
    BackoffStrategy,
    retry_with_backoff,
    retry_with_result,
    with_retry,
    RetryContext,
    LLM_RETRY_CONFIG,
    TOOL_RETRY_CONFIG,
    NO_RETRY_CONFIG,
)

from .circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    CircuitStats,
    CircuitBreakerRegistry,
    get_circuit,
    get_circuit_registry,
    get_llm_circuit,
    get_tool_circuit,
    with_circuit_breaker,
)

from .context import (
    ExecutionContext,
    ExecutionContextManager,
    create_context,
    get_current_context,
    get_correlation_id,
    set_correlation_id,
    get_task_id,
    set_task_id,
    get_current_agent,
    set_current_agent,
    get_trace_path,
    push_trace,
    pop_trace,
    with_context,
    traced,
)

from .logging import (
    AgentLogger,
    configure_logging,
    get_logger,
    log_execution,
    LogLevel,
)

from .validation import (
    ToolInputValidator,
    validate_path,
    validate_file_extension,
    validate_file_size,
    sanitize_string,
    sanitize_dict,
    AgentTaskInput,
    FileReadInput,
    FileSearchInput,
    CodeAnalysisInput,
    PatternMatchInput,
    ExternalToolInput,
)

from .rate_limiter import (
    TokenBucketRateLimiter,
    SlidingWindowRateLimiter,
    RateLimiterRegistry,
    get_rate_limiter,
    get_rate_limiter_registry,
    get_llm_rate_limiter,
    get_external_tool_rate_limiter,
    get_file_read_rate_limiter,
    rate_limited,
    RateLimitContext,
)

from .fallback import (
    FallbackHandler,
    FallbackConfig,
    FallbackResult,
    FallbackAction,
    get_fallback_handler,
    configure_fallback,
    with_fallback,
)

__all__ = [
    # State
    "AgentState",
    "AgentStatus",
    # Registry
    "AgentRegistry",
    "agent_registry",
    # Message
    "AgentMessage",
    "MessageType",
    "MessagePriority",
    "MessageBus",
    "message_bus",
    # Executor
    "DynamicAgentExecutor",
    "SubAgentExecutor",
    "ExecutionTask",
    "ExecutionResult",
    "ExecutionMode",
    # Persistence
    "AgentStatePersistence",
    "CheckpointManager",
    "agent_persistence",
    "checkpoint_manager",
    # Graph Controller
    "AgentGraphController",
    "agent_graph_controller",
    "stop_agent",
    "stop_all_agents",
    "send_user_message",
    "get_agent_graph",
    "check_active_agents",
    "collect_all_findings",
    "cleanup_graph",
    # Errors
    "AgentError",
    "LLMError",
    "LLMRateLimitError",
    "LLMTimeoutError",
    "LLMConnectionError",
    "LLMAuthenticationError",
    "LLMContentFilterError",
    "LLMContextLengthError",
    "LLMInvalidResponseError",
    "ToolError",
    "ToolExecutionError",
    "ToolTimeoutError",
    "ToolNotFoundError",
    "ExternalToolError",
    "AgentCancelledError",
    "AgentTimeoutError",
    "AgentIterationLimitError",
    "StateRecoveryError",
    "InvalidStateTransitionError",
    "CircuitOpenError",
    "ValidationError",
    "InputValidationError",
    "PathTraversalError",
    "ErrorContext",
    "ErrorSeverity",
    "RecoveryStrategy",
    "is_recoverable",
    "get_retry_after",
    "get_recovery_strategy",
    "wrap_exception",
    # Retry
    "RetryConfig",
    "RetryResult",
    "BackoffStrategy",
    "retry_with_backoff",
    "retry_with_result",
    "with_retry",
    "RetryContext",
    "LLM_RETRY_CONFIG",
    "TOOL_RETRY_CONFIG",
    "NO_RETRY_CONFIG",
    # Circuit Breaker
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitState",
    "CircuitStats",
    "CircuitBreakerRegistry",
    "get_circuit",
    "get_circuit_registry",
    "get_llm_circuit",
    "get_tool_circuit",
    "with_circuit_breaker",
    # Context
    "ExecutionContext",
    "ExecutionContextManager",
    "create_context",
    "get_current_context",
    "get_correlation_id",
    "set_correlation_id",
    "get_task_id",
    "set_task_id",
    "get_current_agent",
    "set_current_agent",
    "get_trace_path",
    "push_trace",
    "pop_trace",
    "with_context",
    "traced",
    # Logging
    "AgentLogger",
    "configure_logging",
    "get_logger",
    "log_execution",
    "LogLevel",
    # Validation
    "ToolInputValidator",
    "validate_path",
    "validate_file_extension",
    "validate_file_size",
    "sanitize_string",
    "sanitize_dict",
    "AgentTaskInput",
    "FileReadInput",
    "FileSearchInput",
    "CodeAnalysisInput",
    "PatternMatchInput",
    "ExternalToolInput",
    # Rate Limiter
    "TokenBucketRateLimiter",
    "SlidingWindowRateLimiter",
    "RateLimiterRegistry",
    "get_rate_limiter",
    "get_rate_limiter_registry",
    "get_llm_rate_limiter",
    "get_external_tool_rate_limiter",
    "get_file_read_rate_limiter",
    "rate_limited",
    "RateLimitContext",
    # Fallback
    "FallbackHandler",
    "FallbackConfig",
    "FallbackResult",
    "FallbackAction",
    "get_fallback_handler",
    "configure_fallback",
    "with_fallback",
]
