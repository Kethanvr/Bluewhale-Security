"""
BlueWhale Agent Audit tasks API
Based on LangGraph of Agent audit
"""

import asyncio
import json
import logging
import os
import re
import zipfile
import shutil
from typing import Any, List, Optional, Dict, Set
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import case
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field

from app.api import deps
from app.db.session import get_db, async_session_factory
from app.models.agent_task import (
    AgentTask, AgentEvent, AgentFinding,
    AgentTaskStatus, AgentTaskPhase, AgentEventType,
    VulnerabilitySeverity, FindingStatus,
)
from app.models.project import Project
from app.models.user import User
from app.models.user_config import UserConfig
from app.services.agent.event_manager import EventManager
from app.services.agent.streaming import StreamHandler, StreamEvent, StreamEventType
from app.services.git_ssh_service import GitSSHOperations
from app.core.encryption import decrypt_sensitive_data

logger = logging.getLogger(__name__)
router = APIRouter()

# Running tasks (compatible with old interface)
_running_tasks: Dict[str, Any] = {}

#  Running asyncio Tasks(for forced cancellation)
_running_asyncio_tasks: Dict[str, asyncio.Task] = {}


# ============ Schemas ============

class AgentTaskCreate(BaseModel):
    """create Agent task request"""
    project_id: str = Field(..., description="Project ID")
    name: Optional[str] = Field(None, description="Task name")
    description: Optional[str] = Field(None, description="Task description")
    
    # Audit configuration
    audit_scope: Optional[dict] = Field(None, description="Audit scope")
    target_vulnerabilities: Optional[List[str]] = Field(
        default=["sql_injection", "xss", "command_injection", "path_traversal", "ssrf"],
        description="Target vulnerability type"
    )
    verification_level: str = Field(
        "analysis_only", 
        description="Verification level: analysis_only, sandbox, generate_poc"
    )
    
    # branch
    branch_name: Optional[str] = Field(None, description="branch name")
    
    # exclude pattern
    exclude_patterns: Optional[List[str]] = Field(
        default=["node_modules", "__pycache__", ".git", "*.min.js"],
        description="exclude pattern"
    )
    
    # file range
    target_files: Optional[List[str]] = Field(None, description="Specify files to scan")
    
    # Agent Configuration
    max_iterations: int = Field(50, ge=1, le=200, description="Maximum number of iterations")
    timeout_seconds: int = Field(1800, ge=60, le=7200, description="Timeout (seconds)")


class AgentTaskResponse(BaseModel):
    """Agent task response - Contains all fields required by the front end"""
    id: str
    project_id: str
    name: Optional[str]
    description: Optional[str]
    task_type: str = "agent_audit"
    status: str
    current_phase: Optional[str]
    current_step: Optional[str] = None
    
    # progress statistics
    total_files: int = 0
    indexed_files: int = 0
    analyzed_files: int = 0
    total_chunks: int = 0
    
    # Agent statistics
    total_iterations: int = 0
    tool_calls_count: int = 0
    tokens_used: int = 0
    
    # Discovery statistics (compatible with both naming types)
    findings_count: int = 0
    total_findings: int = 0  # Compatible fields
    verified_count: int = 0
    verified_findings: int = 0  # Compatible fields
    false_positive_count: int = 0
    
    # Severity Statistics
    critical_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    
    # Rating
    quality_score: float = 0.0
    security_score: Optional[float] = None
    
    # progress percentage
    progress_percentage: float = 0.0
    
    # time
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Configuration
    audit_scope: Optional[dict] = None
    target_vulnerabilities: Optional[List[str]] = None
    verification_level: Optional[str] = None
    exclude_patterns: Optional[List[str]] = None
    target_files: Optional[List[str]] = None
    
    # error message
    error_message: Optional[str] = None
    
    class Config:
        from_attributes = True


class AgentEventResponse(BaseModel):
    """Agent incident response"""
    id: str
    task_id: str
    event_type: str
    phase: Optional[str]
    message: Optional[str] = None
    sequence: int
    #  ORM The field name is created_at, serialized as timestamp
    created_at: datetime = Field(serialization_alias="timestamp")

    # Tool related fields
    tool_name: Optional[str] = None
    tool_input: Optional[Dict[str, Any]] = None
    tool_output: Optional[Dict[str, Any]] = None
    tool_duration_ms: Optional[int] = None

    # Other fields
    progress_percent: Optional[float] = None
    finding_id: Optional[str] = None
    tokens_used: Optional[int] = None
    #  ORM The field name is event_metadata, serialized as metadata
    event_metadata: Optional[Dict[str, Any]] = Field(default=None, serialization_alias="metadata")

    model_config = {
        "from_attributes": True,
        "populate_by_name": True,
        "by_alias": True,  #  Key: Make sure to use aliases when serializing
    }


class AgentFindingResponse(BaseModel):
    """Agent Discovery response"""
    id: str
    task_id: str
    vulnerability_type: str
    severity: str
    title: str
    description: Optional[str]
    file_path: Optional[str]
    line_start: Optional[int]
    line_end: Optional[int]
    code_snippet: Optional[str]
    
    is_verified: bool
    #  FIX: Map from ai_confidence in ORM, make Optional with default
    confidence: Optional[float] = Field(default=0.5, validation_alias="ai_confidence")
    status: str
    
    suggestion: Optional[str] = None
    poc: Optional[dict] = None
    
    created_at: datetime
    
    model_config = {
        "from_attributes": True,
        "populate_by_name": True,  # Allow both 'confidence' and 'ai_confidence'
    }


class TaskSummaryResponse(BaseModel):
    """Task summary response"""
    task_id: str
    status: str
    security_score: Optional[int]
    
    total_findings: int
    verified_findings: int
    
    severity_distribution: Dict[str, int]
    vulnerability_types: Dict[str, int]
    
    duration_seconds: Optional[int]
    phases_completed: List[str]


# ============ Background task execution ============

# Running dynamic executor
_running_orchestrators: Dict[str, Any] = {}
# Running event manager (for SSE stream)
_running_event_managers: Dict[str, EventManager] = {}
#  Collection of canceled tasks (cancellation check for predecessor operations)
_cancelled_tasks: Set[str] = set()


def is_task_cancelled(task_id: str) -> bool:
    """Check if the task has been canceled"""
    return task_id in _cancelled_tasks


async def _execute_agent_task(task_id: str):
    """
    Execute in background Agent Task - Use dynamics Agent tree structure
    
    Architecture:OrchestratorAgent As the brain, the dynamic scheduler Agent
    """
    from app.services.agent.agents import OrchestratorAgent, ReconAgent, AnalysisAgent
    from app.services.agent.event_manager import EventManager, AgentEventEmitter
    from app.services.llm.service import LLMService
    from app.services.agent.core import agent_registry
    from app.services.agent.tools import SandboxManager
    from app.core.config import settings
    import time
    
    logger.info(f" Starting execution for task {task_id}")
    sandbox_manager = None
    if settings.SANDBOX_ENABLED:
        sandbox_manager = SandboxManager()
        await sandbox_manager.initialize()
        logger.info(f" Global Sandbox Manager initialized (Available: {sandbox_manager.is_available})")
    else:
        logger.info(" Sandbox is disabled for MVP mode")

    #  Create event managers ahead of time to send live logs as repositories and indexes are cloned
    from app.services.agent.event_manager import EventManager, AgentEventEmitter
    event_manager = EventManager(db_session_factory=async_session_factory)
    event_manager.create_queue(task_id)
    event_emitter = AgentEventEmitter(task_id, event_manager)
    _running_event_managers[task_id] = event_manager

    async with async_session_factory() as db:
        orchestrator = None
        start_time = time.time()

        try:
            # Get tasks
            task = await db.get(AgentTask, task_id, options=[selectinload(AgentTask.project)])
            if not task:
                logger.error(f"Task {task_id} not found")
                return

            # Get project
            project = task.project
            if not project:
                logger.error(f"Project not found for task {task_id}")
                return

            #  Send task start event - Use phase_start Let the front end know that it is entering the preparation stage
            await event_emitter.emit_phase_start("preparation", f" Task starts execution: {project.name}")

            # Update task stage to Preparing
            task.status = AgentTaskStatus.RUNNING
            task.started_at = datetime.now(timezone.utc)
            task.current_phase = AgentTaskPhase.PLANNING  # preparation Correspond PLANNING
            await db.commit()

            # Get the user configuration (needs to be passed before getting the project root directory token)
            user_config = await _get_user_config(db, task.created_by)

            # Extracted from user configuration tokenandSSHKey (for private repository cloning)
            other_config = (user_config or {}).get('otherConfig', {})
            github_token = other_config.get('githubToken') or settings.GITHUB_TOKEN
            gitlab_token = other_config.get('gitlabToken') or settings.GITLAB_TOKEN
            gitea_token = other_config.get('giteaToken') or settings.GITEA_TOKEN

            # DecryptSSHprivate key
            ssh_private_key = None
            if 'sshPrivateKey' in other_config:
                try:
                    encrypted_key = other_config['sshPrivateKey']
                    ssh_private_key = decrypt_sensitive_data(encrypted_key)
                    logger.info("Decrypted successfullySSHprivate key")
                except Exception as e:
                    logger.warning(f"DecryptSSHPrivate key failed: {e}")

            # Get the project root directory (pass the branch and certification specified by the task token/SSHkey)
            #  pass on event_emitter to send cloning progress
            project_root = await _get_project_root(
                project,
                task_id,
                task.branch_name,
                github_token=github_token,
                gitlab_token=gitlab_token,
                gitea_token=gitea_token,  #  New
                ssh_private_key=ssh_private_key,  #  NewSSHkey
                event_emitter=event_emitter,  #  New
            )

            #  automatic correction target_files path
            # If a directory adjustment occurs (e.g. ZIP After decompression, there is only one layer of directories.root was moved down),
            # original target_files (Such as "Prefix/file.php") May not match.
            # We need to detect and remove these invalid prefixes.
            if task.target_files and len(task.target_files) > 0:
                # 1. Check for unmatched files
                all_exist = True
                for tf in task.target_files:
                    if not os.path.exists(os.path.join(project_root, tf)):
                        all_exist = False
                        break
                
                if not all_exist:
                    logger.info(f"Target files path mismatch detected in {project_root}")
                    # Try fixing by path matching
                    # Get the name of the current root directory
                    root_name = os.path.basename(project_root)
                    
                    new_target_files = []
                    fixed_count = 0
                    
                    for tf in task.target_files:
                        # Check if the file ends with root_name beginning (e.g. "PHP-Project/index.php" And root Yes ".../PHP-Project")
                        if tf.startswith(root_name + "/"):
                            fixed_path = tf[len(root_name)+1:]
                            if os.path.exists(os.path.join(project_root, fixed_path)):
                                new_target_files.append(fixed_path)
                                fixed_count += 1
                                continue
                        
                        # If the above does not match, try a brute force search (only for files not found)
                        # This situation is relatively rare. Leave it as is or mark it as lost.
                        if os.path.exists(os.path.join(project_root, tf)):
                            new_target_files.append(tf)
                        else:
                            # try to view tf of basename Operation result
                            basename = os.path.basename(tf)
                            if os.path.exists(os.path.join(project_root, basename)):
                                new_target_files.append(basename)
                                fixed_count += 1
                            else:
                                # If you really cant find it, leave it as is and let the subsequent process report an error or ignore it.
                                new_target_files.append(tf)
                    
                    if fixed_count > 0:
                        logger.info(f" Auto-fixed {fixed_count} target file paths")
                        await event_emitter.emit_info(f" Automatically corrected {fixed_count} path to target file")
                        task.target_files = new_target_files
                        
            #  Revalidate the corrected file
            valid_target_files = []
            if task.target_files:
                for tf in task.target_files:
                    if os.path.exists(os.path.join(project_root, tf)):
                        valid_target_files.append(tf)
                    else:
                        logger.warning(f" Target file not found: {tf}")
                
                if not valid_target_files:
                    logger.warning(" No valid target files found after adjustment!")
                    await event_emitter.emit_warning(" Warning: The specified target file cannot be found, all files will be scanned")
                    task.target_files = None  # Fall back to full scan
                elif len(valid_target_files) < len(task.target_files):
                    logger.warning(f" Partial target files missing. Found {len(valid_target_files)}/{len(task.target_files)}")
                    task.target_files = valid_target_files

            logger.info(f" Task {task_id} started with Dynamic Agent Tree architecture")

            #  Check for cancellation after getting the project root directory
            if is_task_cancelled(task_id):
                logger.info(f"[Cancel] Task {task_id} cancelled after project preparation")
                raise asyncio.CancelledError("Task canceled")

            # create LLM service
            llm_service = LLMService(user_config=user_config)

            # Initialization toolset - Passing exclude patterns and target files as well as pre-initialized sandbox_manager
            #  pass on event_emitter To send indexing progress, pass task_id to support cancellation
            tools = await _initialize_tools(
                project_root,
                llm_service,
                user_config,
                sandbox_manager=sandbox_manager,
                exclude_patterns=task.exclude_patterns,
                target_files=task.target_files,
                project_id=str(project.id),  #  pass on project_id used for RAG
                event_emitter=event_emitter,  #  New
                task_id=task_id,  #  New: Used to cancel checks
            )

            #  Check for cancellation after initializing tool
            if is_task_cancelled(task_id):
                logger.info(f"[Cancel] Task {task_id} cancelled after tools initialization")
                raise asyncio.CancelledError("Task canceled")

            # Create child Agent
            recon_agent = ReconAgent(
                llm_service=llm_service,
                tools=tools.get("recon", {}),
                event_emitter=event_emitter,
            )

            analysis_agent = AnalysisAgent(
                llm_service=llm_service,
                tools=tools.get("analysis", {}),
                event_emitter=event_emitter,
            )

            # create Orchestrator Agent
            orchestrator = OrchestratorAgent(
                llm_service=llm_service,
                tools=tools.get("orchestrator", {}),
                event_emitter=event_emitter,
                sub_agents={
                    "recon": recon_agent,
                    "analysis": analysis_agent,
                },
            )

            #  Set external cancel check callback
            # This ensures that even runner.cancel() failed,Agent can also pass checking Global flag aware cancellation
            def check_global_cancel():
                return is_task_cancelled(task_id)

            orchestrator.set_cancel_callback(check_global_cancel)
            # Also a son Agent settings (although Orchestrator will spread)
            recon_agent.set_cancel_callback(check_global_cancel)
            analysis_agent.set_cancel_callback(check_global_cancel)

            # Register globally
            _running_orchestrators[task_id] = orchestrator
            _running_tasks[task_id] = orchestrator  # Compatible with old cancellation logic
            _running_event_managers[task_id] = event_manager  # used for SSE flow
            
            #  Clean out the old ones Agent Registry to avoid showing multiple trees
            from app.services.agent.core import agent_registry
            agent_registry.clear()
            
            # Register Orchestrator Arrive Agent Registry(Use its built-in methods)
            orchestrator._register_to_registry(task="Root orchestrator for security audit")
            
            await event_emitter.emit_info(" Dynamic Agent Tree structure startup")
            await event_emitter.emit_info(f" Project path: {project_root}")
            
            # Gather project information - Pass exclude pattern and target file
            project_info = await _collect_project_info(
                project_root, 
                project.name,
                exclude_patterns=task.exclude_patterns,
                target_files=task.target_files,
            )
            
            # Update task file statistics
            task.total_files = project_info.get("file_count", 0)
            await db.commit()
            
            # Build input data
            input_data = {
                "project_info": project_info,
                "config": {
                    "target_vulnerabilities": task.target_vulnerabilities or [],
                    "verification_level": task.verification_level or "analysis_only",
                    "exclude_patterns": task.exclude_patterns or [],
                    "target_files": task.target_files or [],
                    "max_iterations": task.max_iterations or 50,
                },
                "project_root": project_root,
                "task_id": task_id,
            }
            
            # execute Orchestrator
            await event_emitter.emit_phase_start("orchestration", " Orchestrator Start organizing the audit process")
            task.current_phase = AgentTaskPhase.ANALYSIS
            await db.commit()
            
            #  will orchestrator.run() packed in asyncio.Task in so that cancellation can be forced
            run_task = asyncio.create_task(orchestrator.run(input_data))
            _running_asyncio_tasks[task_id] = run_task
            
            try:
                result = await run_task
            finally:
                _running_asyncio_tasks.pop(task_id, None)
            
            # Processing results
            duration_ms = int((time.time() - start_time) * 1000)
            
            await db.refresh(task)
            
            if result.success:
                #  CRITICAL FIX: Log and save findings with detailed debugging
                findings = result.data.get("findings", [])
                logger.info(f"[AgentTask] Task {task_id} completed with {len(findings)} findings from Orchestrator")

                #  Debug: Log each finding for verification
                for i, f in enumerate(findings[:5]):  # Log first 5
                    if isinstance(f, dict):
                        logger.debug(f"[AgentTask] Finding {i+1}: {f.get('title', 'N/A')[:50]} - {f.get('severity', 'N/A')}")

                #  v2.1: pass on project_root for file path verification
                saved_count = await _save_findings(db, task_id, findings, project_root=project_root)
                logger.info(f"[AgentTask] Saved {saved_count}/{len(findings)} findings (filtered {len(findings) - saved_count} hallucinations)")

                # Update task statistics
                #  CRITICAL FIX: Check the cancellation status again before setup is complete
                # avoid "The backend continues running after cancellation and is eventually marked as complete" question
                if is_task_cancelled(task_id):
                    logger.info(f"[AgentTask] Task {task_id} was cancelled, overriding success result")
                    task.status = AgentTaskStatus.CANCELLED
                else:
                    task.status = AgentTaskStatus.COMPLETED
                task.completed_at = datetime.now(timezone.utc)
                task.current_phase = AgentTaskPhase.REPORTING
                task.findings_count = saved_count  #  v2.1: Use the actual saved quantity (to rule out hallucinations)

                #  CRITICAL FIX: Accumulate all children Agent statistics, not just Orchestrator of
                total_iterations = result.iterations
                tool_calls_count = result.tool_calls
                tokens_used = result.tokens_used

                if hasattr(orchestrator, 'sub_agents'):
                    for agent in orchestrator.sub_agents.values():
                        if hasattr(agent, 'get_stats'):
                            sub_stats = agent.get_stats()
                            total_iterations += sub_stats.get("iterations", 0)
                            tool_calls_count += sub_stats.get("tool_calls", 0)
                            tokens_used += sub_stats.get("tokens_used", 0)

                task.total_iterations = total_iterations
                task.tool_calls_count = tool_calls_count
                task.tokens_used = tokens_used

                #  Number of statistical files
                # analyzed_files = The actual number of files scanned (equal to total_files)
                # files_with_findings = Number of unique files with vulnerabilities found
                task.analyzed_files = task.total_files  # Agent Scanned all matching files

                files_with_findings_set = set()
                for f in findings:
                    if isinstance(f, dict):
                        file_path = f.get("file_path") or f.get("file") or f.get("location", "").split(":")[0]
                        if file_path:
                            files_with_findings_set.add(file_path)
                task.files_with_findings = len(files_with_findings_set)

                # Statistics severity and verification status
                verified_count = 0
                for f in findings:
                    if isinstance(f, dict):
                        sev = str(f.get("severity", "low")).lower()
                        if sev == "critical":
                            task.critical_count += 1
                        elif sev == "high":
                            task.high_count += 1
                        elif sev == "medium":
                            task.medium_count += 1
                        elif sev == "low":
                            task.low_count += 1
                        #  Statistically verified findings
                        if f.get("is_verified") or f.get("verdict") == "confirmed":
                            verified_count += 1
                task.verified_count = verified_count
                
                # Calculate safety score
                task.security_score = _calculate_security_score(findings)
                task.quality_score = _calculate_security_score(findings)
                #  Note: progress_percentage It is a calculated property and does not need to be set manually.
                # When status = COMPLETED will automatically return when 100.0
                
                await db.commit()
                
                await event_emitter.emit_task_complete(
                    findings_count=len(findings),
                    duration_ms=duration_ms,
                )
                
                logger.info(f" Task {task_id} completed: {len(findings)} findings, {duration_ms}ms")
            else:
                #  Check if the failure is caused by cancellation
                if result.error == "Task canceled":
                    # The status may have been cancel API Update, just ensure consistency
                    if task.status != AgentTaskStatus.CANCELLED:
                        task.status = AgentTaskStatus.CANCELLED
                        task.completed_at = datetime.now(timezone.utc)
                        await db.commit()
                    logger.info(f" Task {task_id} cancelled")
                else:
                    task.status = AgentTaskStatus.FAILED
                    task.error_message = result.error or "Unknown error"
                    task.completed_at = datetime.now(timezone.utc)
                    await db.commit()
                    
                    await event_emitter.emit_error(result.error or "Unknown error")
                    logger.error(f" Task {task_id} failed: {result.error}")
            
        except asyncio.CancelledError:
            logger.info(f"Task {task_id} cancelled")
            try:
                task = await db.get(AgentTask, task_id)
                if task:
                    task.status = AgentTaskStatus.CANCELLED
                    task.completed_at = datetime.now(timezone.utc)
                    await db.commit()
            except Exception:
                pass
                
        except Exception as e:
            logger.error(f"Task {task_id} failed: {e}", exc_info=True)
            
            try:
                task = await db.get(AgentTask, task_id)
                if task:
                    task.status = AgentTaskStatus.FAILED
                    task.error_message = str(e)[:1000]
                    task.completed_at = datetime.now(timezone.utc)
                    await db.commit()
            except Exception as db_error:
                logger.error(f"Failed to update task status: {db_error}")
        
        finally:
            #  Save before cleaning Agent tree to database
            try:
                async with async_session_factory() as save_db:
                    await _save_agent_tree(save_db, task_id)
            except Exception as save_error:
                logger.error(f"Failed to save agent tree: {save_error}")

            # clean up
            _running_orchestrators.pop(task_id, None)
            _running_tasks.pop(task_id, None)
            _running_event_managers.pop(task_id, None)
            _running_asyncio_tasks.pop(task_id, None)  #  clean up asyncio task
            _cancelled_tasks.discard(task_id)  #  clean cancel flag

            #  clean the whole Agent Registry (including all sub- Agent)
            agent_registry.clear()

            logger.debug(f"Task {task_id} cleaned up")


async def _get_user_config(db: AsyncSession, user_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """Get user configuration"""
    if not user_id:
        return None
    
    try:
        from app.api.v1.endpoints.config import (
            decrypt_config, 
            SENSITIVE_LLM_FIELDS, SENSITIVE_OTHER_FIELDS
        )
        
        result = await db.execute(
            select(UserConfig).where(UserConfig.user_id == user_id)
        )
        config = result.scalar_one_or_none()
        
        if config and config.llm_config:
            user_llm_config = json.loads(config.llm_config) if config.llm_config else {}
            user_other_config = json.loads(config.other_config) if config.other_config else {}
            
            user_llm_config = decrypt_config(user_llm_config, SENSITIVE_LLM_FIELDS)
            user_other_config = decrypt_config(user_other_config, SENSITIVE_OTHER_FIELDS)
            
            return {
                "llmConfig": user_llm_config,
                "otherConfig": user_other_config,
            }
    except Exception as e:
        logger.warning(f"Failed to get user config: {e}")
    
    return None


async def _initialize_tools(
    project_root: str,
    llm_service,
    user_config: Optional[Dict[str, Any]],
    sandbox_manager: Optional[Any],  # Pass pre-initialized SandboxManager
    exclude_patterns: Optional[List[str]] = None,
    target_files: Optional[List[str]] = None,
    project_id: Optional[str] = None,  #  used for RAG collection_name
    event_emitter: Optional[Any] = None,  #  New: Used to send real-time logs
    task_id: Optional[str] = None,  #  New: Used to cancel checks
) -> Dict[str, Dict[str, Any]]:
    """Initialization toolset

    Args:
        project_root: Project root directory
        llm_service: LLM service
        user_config: User configuration
        sandbox_manager: sandbox manager
        exclude_patterns: exclude pattern list
        target_files: Target file list
        project_id: Project ID(for RAG collection_name)
        event_emitter: Event sender (for sending real-time logs)
        task_id: Task ID(for canceling the check)
    """
    from app.services.agent.tools import (
        FileReadTool, FileSearchTool, ListFilesTool,
        PatternMatchTool, CodeAnalysisTool, DataFlowAnalysisTool,
        SemgrepTool, BanditTool, GitleaksTool,
        NpmAuditTool, SafetyTool, TruffleHogTool, OSVScannerTool,  #  Added missing tools
        ThinkTool, ReflectTool,
        CreateVulnerabilityReportTool,
        VulnerabilityValidationTool,
    )
    from app.services.agent.knowledge import (
        SecurityKnowledgeQueryTool,
        GetVulnerabilityKnowledgeTool,
    )
    from app.core.config import settings

    RAGQueryTool = SecurityCodeSearchTool = FunctionContextTool = None
    CodeIndexer = CodeRetriever = EmbeddingService = IndexUpdateMode = None
    if settings.RAG_ENABLED and settings.EMBEDDING_ENABLED:
        from app.services.agent.tools import RAGQueryTool, SecurityCodeSearchTool, FunctionContextTool
        from app.services.rag import CodeIndexer, CodeRetriever, EmbeddingService, IndexUpdateMode

    # Helper function: send event
    async def emit(message: str, level: str = "info"):
        if event_emitter:
            logger.debug(f"[EMIT-TOOLS] Sending {level}: {message[:60]}...")
            if level == "info":
                await event_emitter.emit_info(message)
            elif level == "warning":
                await event_emitter.emit_warning(message)
            elif level == "error":
                await event_emitter.emit_error(message)
        else:
            logger.warning(f"[EMIT-TOOLS] No event_emitter, skipping: {message[:60]}...")

    # ============  initialization RAG system ============
    retriever = None
    if settings.RAG_ENABLED and settings.EMBEDDING_ENABLED:
        try:
            await emit(" Initializing RAG system...")

            user_llm_config = (user_config or {}).get('llmConfig', {})
            user_other_config = (user_config or {}).get('otherConfig', {})
            user_embedding_config = user_other_config.get('embedding_config', {})

            embedding_provider = (
                user_embedding_config.get('provider')
                or getattr(settings, 'EMBEDDING_PROVIDER', 'openai')
            )
            embedding_model = (
                user_embedding_config.get('model')
                or getattr(settings, 'EMBEDDING_MODEL', 'text-embedding-3-small')
            )
            embedding_api_key = (
                user_embedding_config.get('api_key')
                or getattr(settings, 'EMBEDDING_API_KEY', None)
                or user_llm_config.get('llmApiKey')
                or getattr(settings, 'LLM_API_KEY', '')
                or ''
            )
            embedding_base_url = (
                user_embedding_config.get('base_url')
                or getattr(settings, 'EMBEDDING_BASE_URL', None)
                or None
            )

            embedding_service = EmbeddingService(
                provider=embedding_provider,
                model=embedding_model,
                api_key=embedding_api_key,
                base_url=embedding_base_url,
            )
            collection_name = f"project_{project_id}" if project_id else "default_project"
            _ = CodeIndexer(
                collection_name=collection_name,
                embedding_service=embedding_service,
                persist_directory=settings.VECTOR_DB_PATH,
            )
            retriever = CodeRetriever(
                collection_name=collection_name,
                embedding_service=embedding_service,
                persist_directory=settings.VECTOR_DB_PATH,
                api_key=embedding_api_key,
            )
            await emit(" RAG System initialization successful")
        except Exception as e:
            logger.warning(f" RAG System initialization failed: {e}")
            await emit(f" RAG System initialization failed: {e}", "warning")
            retriever = None
    else:
        await emit(" RAG/Embedding Disabled, skips vector index initialization")

    # basic tools - Pass exclude pattern and target file
    base_tools = {
        "read_file": FileReadTool(project_root, exclude_patterns, target_files),
        "list_files": ListFilesTool(project_root, exclude_patterns, target_files),
        "search_code": FileSearchTool(project_root, exclude_patterns, target_files),
        "think": ThinkTool(),
        "reflect": ReflectTool(),
    }
    
    # Recon Tools
    recon_tools = {
        **base_tools,
    }

    if sandbox_manager:
        recon_tools.update({
            #  external reconnaissance tools (Recon Stages also require the use of these tools to gather preliminary information)
            "semgrep_scan": SemgrepTool(project_root, sandbox_manager),
            "bandit_scan": BanditTool(project_root, sandbox_manager),
            "gitleaks_scan": GitleaksTool(project_root, sandbox_manager),
            "npm_audit": NpmAuditTool(project_root, sandbox_manager),
            "safety_scan": SafetyTool(project_root, sandbox_manager),
            "trufflehog_scan": TruffleHogTool(project_root, sandbox_manager),
            "osv_scan": OSVScannerTool(project_root, sandbox_manager),
        })

    #  Register RAG Tools arrive Recon Agent
    if retriever:
        recon_tools["rag_query"] = RAGQueryTool(retriever)
        logger.info(" RAG Tools (rag_query) Already registered to Recon Agent")
    
    # Analysis Tools
    #  Import smart scanning tools
    from app.services.agent.tools import SmartScanTool, QuickAuditTool
    
    analysis_tools = {
        **base_tools,
        #  Smart scanning tool (recommended to use first)
        "smart_scan": SmartScanTool(project_root),
        "quick_audit": QuickAuditTool(project_root),
        # Pattern matching tool (enhanced version)
        "pattern_match": PatternMatchTool(project_root),
        # data flow analysis
        "dataflow_analysis": DataFlowAnalysisTool(llm_service),
        # Security knowledge query
        "query_security_knowledge": SecurityKnowledgeQueryTool(),
        "get_vulnerability_knowledge": GetVulnerabilityKnowledgeTool(),
    }

    if sandbox_manager:
        analysis_tools.update({
            # External security tools (Incoming shared sandbox_manager)
            "semgrep_scan": SemgrepTool(project_root, sandbox_manager),
            "bandit_scan": BanditTool(project_root, sandbox_manager),
            "gitleaks_scan": GitleaksTool(project_root, sandbox_manager),
            "npm_audit": NpmAuditTool(project_root, sandbox_manager),
            "safety_scan": SafetyTool(project_root, sandbox_manager),
            "trufflehog_scan": TruffleHogTool(project_root, sandbox_manager),
            "osv_scan": OSVScannerTool(project_root, sandbox_manager),
        })

    #  Register RAG Tools arrive Analysis Agent
    if retriever:
        analysis_tools["rag_query"] = RAGQueryTool(retriever)
        analysis_tools["security_search"] = SecurityCodeSearchTool(retriever)
        analysis_tools["function_context"] = FunctionContextTool(retriever)
        logger.info(" RAG Tools (rag_query, security_search, function_context) Already registered to Analysis Agent")
    else:
        logger.warning(" RAG not initialized,rag_query/security_search/function_context Tool is not available")
    
    # Verification Tools
    #  Import sandbox tools
    from app.services.agent.tools import (
        SandboxTool, SandboxHttpTool, VulnerabilityVerifyTool,
        # Multilingual code testing tool
        PhpTestTool, PythonTestTool, JavaScriptTestTool, JavaTestTool,
        GoTestTool, RubyTestTool, ShellTestTool, UniversalCodeTestTool,
        # Special tools for vulnerability verification
        CommandInjectionTestTool, SqlInjectionTestTool, XssTestTool,
        PathTraversalTestTool, SstiTestTool, DeserializationTestTool,
        UniversalVulnTestTool,
        #  New: Universal code execution tool (LLM driven Fuzzing Harness)
        RunCodeTool, ExtractFunctionTool,
    )

    verification_tools = {}
    if sandbox_manager:
        verification_tools = {
            **base_tools,
            #  Sandbox verification tool
            "sandbox_exec": SandboxTool(sandbox_manager),
            "sandbox_http": SandboxHttpTool(sandbox_manager),
            "verify_vulnerability": VulnerabilityVerifyTool(sandbox_manager),

            #  Multilingual code testing tool
            "php_test": PhpTestTool(sandbox_manager, project_root),
            "python_test": PythonTestTool(sandbox_manager, project_root),
            "javascript_test": JavaScriptTestTool(sandbox_manager, project_root),
            "java_test": JavaTestTool(sandbox_manager, project_root),
            "go_test": GoTestTool(sandbox_manager, project_root),
            "ruby_test": RubyTestTool(sandbox_manager, project_root),
            "shell_test": ShellTestTool(sandbox_manager, project_root),
            "universal_code_test": UniversalCodeTestTool(sandbox_manager, project_root),

            #  Special tools for vulnerability verification
            "test_command_injection": CommandInjectionTestTool(sandbox_manager, project_root),
            "test_sql_injection": SqlInjectionTestTool(sandbox_manager, project_root),
            "test_xss": XssTestTool(sandbox_manager, project_root),
            "test_path_traversal": PathTraversalTestTool(sandbox_manager, project_root),
            "test_ssti": SstiTestTool(sandbox_manager, project_root),
            "test_deserialization": DeserializationTestTool(sandbox_manager, project_root),
            "universal_vuln_test": UniversalVulnTestTool(sandbox_manager, project_root),

            #  New: Universal code execution tool (LLM driven Fuzzing Harness)
            "run_code": RunCodeTool(sandbox_manager, project_root),
            "extract_function": ExtractFunctionTool(project_root),

            # reporting tools -  v2.1: pass on project_root for document verification
            "create_vulnerability_report": CreateVulnerabilityReportTool(project_root),
        }
    
    # Orchestrator Tools (mainly thinking tools)
    orchestrator_tools = {
        "think": ThinkTool(),
        "reflect": ReflectTool(),
    }
    
    return {
        "recon": recon_tools,
        "analysis": analysis_tools,
        "orchestrator": orchestrator_tools,
    }


async def _collect_project_info(
    project_root: str, 
    project_name: str,
    exclude_patterns: Optional[List[str]] = None,
    target_files: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Gather project information
    
    Args:
        project_root: Project root directory
        project_name: Project name
        exclude_patterns: exclude pattern list
        target_files: Target file list
    
     Important: When specified target_files When , the returned project structure should only contain information related to the target file.
    to ensure Orchestrator Kazuko Agent What you see is a consistent, filtered view.
    """
    import fnmatch
    
    info = {
        "name": project_name,
        "root": project_root,
        "languages": [],
        "file_count": 0,
        "structure": {},
    }
    
    try:
        # Directories excluded by default
        exclude_dirs = {
            "node_modules", "__pycache__", ".git", "venv", ".venv",
            "build", "dist", "target", ".idea", ".vscode",
        }
        
        # Extract directories from user-configured exclusion patterns
        if exclude_patterns:
            for pattern in exclude_patterns:
                if pattern.endswith("/**"):
                    exclude_dirs.add(pattern[:-3])
                elif "/" not in pattern and "*" not in pattern:
                    exclude_dirs.add(pattern)
        
        # target file collection
        target_files_set = set(target_files) if target_files else None
        
        lang_map = {
            ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
            ".java": "Java", ".go": "Go", ".php": "PHP",
            ".rb": "Ruby", ".rs": "Rust", ".c": "C", ".cpp": "C++",
        }
        
        #  Collect filtered file list
        filtered_files = []
        filtered_dirs = set()
        
        for root, dirs, files in os.walk(project_root):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            
            for f in files:
                relative_path = os.path.relpath(os.path.join(root, f), project_root)
                
                # Check if it is in the target file list
                if target_files_set and relative_path not in target_files_set:
                    continue
                
                # Check exclusion patterns
                should_skip = False
                if exclude_patterns:
                    for pattern in exclude_patterns:
                        if fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(f, pattern):
                            should_skip = True
                            break
                if should_skip:
                    continue
                
                info["file_count"] += 1
                filtered_files.append(relative_path)
                
                #  The directory where the collection files are located
                dir_path = os.path.dirname(relative_path)
                if dir_path:
                    # Add a directory and its parent directory
                    parts = dir_path.split(os.sep)
                    for i in range(len(parts)):
                        filtered_dirs.add(os.sep.join(parts[:i+1]))
                
                ext = os.path.splitext(f)[1].lower()
                if ext in lang_map and lang_map[ext] not in info["languages"]:
                    info["languages"].append(lang_map[ext])
        
        #  Different structure information is generated depending on whether there are target file restrictions.
        if target_files_set:
            # When a target file is specified, only the target file and related directories are displayed.
            info["structure"] = {
                "directories": sorted(list(filtered_dirs))[:20],
                "files": filtered_files[:30],
                "scope_limited": True,  #  Mark this as a scoped view
                "scope_message": f"The audit scope is limited to {len(filtered_files)} specified files",
            }
        else:
            # When auditing the entire project, display the top-level directory structure
            try:
                top_items = os.listdir(project_root)
                info["structure"] = {
                    "directories": [d for d in top_items if os.path.isdir(os.path.join(project_root, d)) and d not in exclude_dirs],
                    "files": [f for f in top_items if os.path.isfile(os.path.join(project_root, f))][:20],
                    "scope_limited": False,
                }
            except Exception:
                pass
            
    except Exception as e:
        logger.warning(f"Failed to collect project info: {e}")
    
    return info


async def _save_findings(
    db: AsyncSession,
    task_id: str,
    findings: List[Dict],
    project_root: Optional[str] = None,
) -> int:
    """
    Save findings to database

     Enhanced version: supports multiple Agent Output format, robust field mapping
     v2.1: Add file path validation, filter hallucination discovery

    Args:
        db: database session
        task_id: TaskID
        findings: discovery list
        project_root: Project root directory (used to verify file paths)

    Returns:
        int: Actual number of discoveries saved
    """
    from app.models.agent_task import VulnerabilityType

    logger.info(f"[SaveFindings] Starting to save {len(findings)} findings for task {task_id}")

    if not findings:
        logger.warning(f"[SaveFindings] No findings to save for task {task_id}")
        return 0

    #  Case-insensitive mapping preparation
    severity_map = {
        "critical": VulnerabilitySeverity.CRITICAL,
        "high": VulnerabilitySeverity.HIGH,
        "medium": VulnerabilitySeverity.MEDIUM,
        "low": VulnerabilitySeverity.LOW,
        "info": VulnerabilitySeverity.INFO,
    }

    type_map = {
        "sql_injection": VulnerabilityType.SQL_INJECTION,
        "nosql_injection": VulnerabilityType.NOSQL_INJECTION,
        "xss": VulnerabilityType.XSS,
        "command_injection": VulnerabilityType.COMMAND_INJECTION,
        "code_injection": VulnerabilityType.CODE_INJECTION,
        "path_traversal": VulnerabilityType.PATH_TRAVERSAL,
        "ssrf": VulnerabilityType.SSRF,
        "xxe": VulnerabilityType.XXE,
        "auth_bypass": VulnerabilityType.AUTH_BYPASS,
        "idor": VulnerabilityType.IDOR,
        "sensitive_data_exposure": VulnerabilityType.SENSITIVE_DATA_EXPOSURE,
        "hardcoded_secret": VulnerabilityType.HARDCODED_SECRET,
        "deserialization": VulnerabilityType.DESERIALIZATION,
        "weak_crypto": VulnerabilityType.WEAK_CRYPTO,
        "file_inclusion": VulnerabilityType.FILE_INCLUSION,
        "race_condition": VulnerabilityType.RACE_CONDITION,
        "business_logic": VulnerabilityType.BUSINESS_LOGIC,
        "memory_corruption": VulnerabilityType.MEMORY_CORRUPTION,
    }

    saved_count = 0
    logger.info(f"Saving {len(findings)} findings for task {task_id}")

    for finding in findings:
        if not isinstance(finding, dict):
            logger.debug(f"[SaveFindings] Skipping non-dict finding: {type(finding)}")
            continue

        try:
            #  Handle severity (case-insensitive, support multiple field names)
            raw_severity = str(
                finding.get("severity") or
                finding.get("risk") or
                "medium"
            ).lower().strip()
            severity_enum = severity_map.get(raw_severity, VulnerabilitySeverity.MEDIUM)

            #  Handle vulnerability type (case-insensitive & snake_case normalization)
            # Support multiple field names: vulnerability_type, type, vuln_type
            raw_type = str(
                finding.get("vulnerability_type") or
                finding.get("type") or
                finding.get("vuln_type") or
                "other"
            ).lower().strip().replace(" ", "_").replace("-", "_")

            type_enum = type_map.get(raw_type, VulnerabilityType.OTHER)

            #  Additional fallback for common Agent output variations
            if "sqli" in raw_type or "sql" in raw_type:
                type_enum = VulnerabilityType.SQL_INJECTION
            if "xss" in raw_type:
                type_enum = VulnerabilityType.XSS
            if "rce" in raw_type or "command" in raw_type or "cmd" in raw_type:
                type_enum = VulnerabilityType.COMMAND_INJECTION
            if "traversal" in raw_type or "lfi" in raw_type or "rfi" in raw_type:
                type_enum = VulnerabilityType.PATH_TRAVERSAL
            if "ssrf" in raw_type:
                type_enum = VulnerabilityType.SSRF
            if "xxe" in raw_type:
                type_enum = VulnerabilityType.XXE
            if "auth" in raw_type:
                type_enum = VulnerabilityType.AUTH_BYPASS
            if "secret" in raw_type or "credential" in raw_type or "password" in raw_type:
                type_enum = VulnerabilityType.HARDCODED_SECRET
            if "deserial" in raw_type:
                type_enum = VulnerabilityType.DESERIALIZATION

            #  Handle file path (support multiple field names)
            file_path = (
                finding.get("file_path") or
                finding.get("file") or
                finding.get("location", "").split(":")[0] if ":" in finding.get("location", "") else finding.get("location")
            )

            #  v2.1: File path verification - filter hallucination discovery
            if project_root and file_path:
                # Clean path (remove possible line numbers)
                clean_path = file_path.split(":")[0].strip() if ":" in file_path else file_path.strip()
                full_path = os.path.join(project_root, clean_path)

                if not os.path.isfile(full_path):
                    # try as absolute path
                    if not (os.path.isabs(clean_path) and os.path.isfile(clean_path)):
                        logger.warning(
                            f"[SaveFindings]  Skip the hallucinations and discover: File does not exist '{file_path}' "
                            f"(title: {finding.get('title', 'N/A')[:50]})"
                        )
                        continue  # Skip this discovery

            #  Handle line numbers (support multiple formats)
            line_start = finding.get("line_start") or finding.get("line")
            if not line_start and ":" in finding.get("location", ""):
                try:
                    line_start = int(finding.get("location", "").split(":")[1])
                except (ValueError, IndexError):
                    line_start = None

            line_end = finding.get("line_end") or line_start

            #  Handle code snippet (support multiple field names)
            code_snippet = (
                finding.get("code_snippet") or
                finding.get("code") or
                finding.get("vulnerable_code")
            )

            #  Handle title (generate from type if not provided)
            title = finding.get("title")
            if not title:
                # Generate title from vulnerability type and file
                type_display = raw_type.replace("_", " ").title()
                if file_path:
                    title = f"{type_display} in {os.path.basename(file_path)}"
                else:
                    title = f"{type_display} Vulnerability"

            #  Handle description (support multiple field names)
            description = (
                finding.get("description") or
                finding.get("details") or
                finding.get("explanation") or
                finding.get("impact") or
                ""
            )

            #  Handle suggestion/recommendation
            suggestion = (
                finding.get("suggestion") or
                finding.get("recommendation") or
                finding.get("remediation") or
                finding.get("fix")
            )

            #  Handle confidence (map to ai_confidence field in model)
            confidence = finding.get("confidence") or finding.get("ai_confidence") or 0.5
            if isinstance(confidence, str):
                try:
                    confidence = float(confidence)
                except ValueError:
                    confidence = 0.5

            #  Handle verification status
            is_verified = finding.get("is_verified", False)
            if finding.get("verdict") == "confirmed":
                is_verified = True

            #  Handle PoC information
            poc_data = finding.get("poc", {})
            has_poc = bool(poc_data)
            poc_code = None
            poc_description = None
            poc_steps = None

            if isinstance(poc_data, dict):
                poc_description = poc_data.get("description")
                poc_steps = poc_data.get("steps")
                poc_code = poc_data.get("payload") or poc_data.get("code")
            elif isinstance(poc_data, str):
                poc_description = poc_data

            #  Handle verification details
            verification_method = finding.get("verification_method")
            verification_result = None
            if finding.get("verification_details"):
                verification_result = {"details": finding.get("verification_details")}

            #  Handle CWE and CVSS
            cwe_id = finding.get("cwe_id") or finding.get("cwe")
            cvss_score = finding.get("cvss_score") or finding.get("cvss")
            if isinstance(cvss_score, str):
                try:
                    cvss_score = float(cvss_score)
                except ValueError:
                    cvss_score = None

            db_finding = AgentFinding(
                id=str(uuid4()),
                task_id=task_id,
                vulnerability_type=type_enum,
                severity=severity_enum,
                title=title[:500] if title else "Unknown Vulnerability",
                description=description[:5000] if description else "",
                file_path=file_path[:500] if file_path else None,
                line_start=line_start,
                line_end=line_end,
                code_snippet=code_snippet[:10000] if code_snippet else None,
                suggestion=suggestion[:5000] if suggestion else None,
                is_verified=is_verified,
                ai_confidence=confidence,  #  FIX: Use ai_confidence, not confidence
                status=FindingStatus.VERIFIED if is_verified else FindingStatus.NEW,
                #  Additional fields
                has_poc=has_poc,
                poc_code=poc_code,
                poc_description=poc_description,
                poc_steps=poc_steps,
                verification_method=verification_method,
                verification_result=verification_result,
                cvss_score=cvss_score,
                # References for CWE
                references=[{"cwe": cwe_id}] if cwe_id else None,
            )
            db.add(db_finding)
            saved_count += 1
            logger.debug(f"[SaveFindings] Prepared finding: {title[:50]}... ({severity_enum})")

        except Exception as e:
            logger.warning(f"Failed to save finding: {e}, data: {finding}")
            import traceback
            logger.debug(f"[SaveFindings] Traceback: {traceback.format_exc()}")

    logger.info(f"Successfully prepared {saved_count} findings for commit")

    try:
        await db.commit()
        logger.info(f"[SaveFindings] Successfully committed {saved_count} findings to database")
    except Exception as e:
        logger.error(f"Failed to commit findings: {e}")
        await db.rollback()

    return saved_count


def _calculate_security_score(findings: List[Dict]) -> float:
    """Calculate safety score"""
    if not findings:
        return 100.0

    # Deductions are calculated based on the severity of the findings
    deductions = {
        "critical": 25,
        "high": 15,
        "medium": 8,
        "low": 3,
        "info": 1,
    }

    total_deduction = 0
    for f in findings:
        if isinstance(f, dict):
            sev = f.get("severity", "low")
            total_deduction += deductions.get(sev, 3)

    score = max(0, 100 - total_deduction)
    return float(score)


async def _save_agent_tree(db: AsyncSession, task_id: str) -> None:
    """
    save Agent tree to database

     Called before the task is completed, the memory will be Agent Persist tree to database
    """
    from app.models.agent_task import AgentTreeNode
    from app.services.agent.core import agent_registry

    try:
        tree = agent_registry.get_agent_tree()
        nodes = tree.get("nodes", {})

        if not nodes:
            logger.warning(f"[SaveAgentTree] No agent nodes to save for task {task_id}")
            return

        logger.info(f"[SaveAgentTree] Saving {len(nodes)} agent nodes for task {task_id}")

        # Calculate the depth of each node
        def get_depth(agent_id: str, visited: set = None) -> int:
            if visited is None:
                visited = set()
            if agent_id in visited:
                return 0
            visited.add(agent_id)
            node = nodes.get(agent_id)
            if not node:
                return 0
            parent_id = node.get("parent_id")
            if not parent_id:
                return 0
            return 1 + get_depth(parent_id, visited)

        saved_count = 0
        for agent_id, node_data in nodes.items():
            # get Agent Instance statistics
            agent_instance = agent_registry.get_agent(agent_id)
            iterations = 0
            tool_calls = 0
            tokens_used = 0

            if agent_instance and hasattr(agent_instance, 'get_stats'):
                stats = agent_instance.get_stats()
                iterations = stats.get("iterations", 0)
                tool_calls = stats.get("tool_calls", 0)
                tokens_used = stats.get("tokens_used", 0)

            # Get the number of discoveries from the results
            findings_count = 0
            result_summary = None
            if node_data.get("result"):
                result = node_data.get("result", {})
                if isinstance(result, dict):
                    findings_count = len(result.get("findings", []))
                    if result.get("summary"):
                        result_summary = str(result.get("summary"))[:2000]

            tree_node = AgentTreeNode(
                id=str(uuid4()),
                task_id=task_id,
                agent_id=agent_id,
                agent_name=node_data.get("name", "Unknown"),
                agent_type=node_data.get("type", "unknown"),
                parent_agent_id=node_data.get("parent_id"),
                depth=get_depth(agent_id),
                task_description=node_data.get("task"),
                knowledge_modules=node_data.get("knowledge_modules"),
                status=node_data.get("status", "unknown"),
                result_summary=result_summary,
                findings_count=findings_count,
                iterations=iterations,
                tool_calls=tool_calls,
                tokens_used=tokens_used,
            )
            db.add(tree_node)
            saved_count += 1

        await db.commit()
        logger.info(f"[SaveAgentTree] Successfully saved {saved_count} agent nodes to database")

    except Exception as e:
        logger.error(f"[SaveAgentTree] Failed to save agent tree: {e}", exc_info=True)
        await db.rollback()


# ============ API Endpoints ============

@router.post("/", response_model=AgentTaskResponse)
async def create_agent_task(
    request: AgentTaskCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Create and start Agent Audit tasks
    """
    # Verification project
    project = await db.get(Project, request.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project does not exist")
    
    if project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have access to this project")
    
    # Create task
    task = AgentTask(
        id=str(uuid4()),
        project_id=project.id,
        name=request.name or f"Agent Audit - {datetime.now().strftime('%Y%m%d_%H%M%S')}",
        description=request.description,
        status=AgentTaskStatus.PENDING,
        current_phase=AgentTaskPhase.PLANNING,
        target_vulnerabilities=request.target_vulnerabilities,
        verification_level=request.verification_level or "analysis_only",
        branch_name=request.branch_name,  # Save user-selected branch
        exclude_patterns=request.exclude_patterns,
        target_files=request.target_files,
        max_iterations=request.max_iterations or 50,
        timeout_seconds=request.timeout_seconds or 1800,
        created_by=current_user.id,
    )
    
    db.add(task)
    await db.commit()
    await db.refresh(task)
    
    # Auto-execute immediately since no background worker
    import asyncio
    asyncio.create_task(_execute_agent_task(task.id))
    
    logger.info(f"Created agent task {task.id} for project {project.name}")
    
    return task


@router.get("/", response_model=List[AgentTaskResponse])
async def list_agent_tasks(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    get Agent task list
    """
    # Get user's items
    projects_result = await db.execute(
        select(Project.id).where(Project.owner_id == current_user.id)
    )
    user_project_ids = [p[0] for p in projects_result.fetchall()]
    
    if not user_project_ids:
        return []
    
    # Build query
    query = select(AgentTask).where(AgentTask.project_id.in_(user_project_ids))
    
    if project_id:
        query = query.where(AgentTask.project_id == project_id)
    
    if status:
        try:
            status_enum = AgentTaskStatus(status)
            query = query.where(AgentTask.status == status_enum)
        except ValueError:
            pass
    
    query = query.order_by(AgentTask.created_at.desc())
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    tasks = result.scalars().all()
    
    return tasks


@router.get("/{task_id}", response_model=AgentTaskResponse)
async def get_agent_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    get Agent Mission details
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    # Check permissions
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    # Build the response, ensuring all fields are included
    try:
        # Calculate progress percentage
        progress = 0.0
        if hasattr(task, 'progress_percentage'):
            progress = task.progress_percentage
        elif task.status == AgentTaskStatus.COMPLETED:
            progress = 100.0
        elif task.status in [AgentTaskStatus.FAILED, AgentTaskStatus.CANCELLED]:
            progress = 0.0
        
        #  from running Orchestrator Get real-time statistics
        total_iterations = task.total_iterations or 0
        tool_calls_count = task.tool_calls_count or 0
        tokens_used = task.tokens_used or 0
        
        orchestrator = _running_orchestrators.get(task_id)
        if orchestrator and task.status == AgentTaskStatus.RUNNING:
            # from Orchestrator Get statistics
            stats = orchestrator.get_stats()
            total_iterations = stats.get("iterations", 0)
            tool_calls_count = stats.get("tool_calls", 0)
            tokens_used = stats.get("tokens_used", 0)
            
            # Accumulator Agent statistics
            if hasattr(orchestrator, 'sub_agents'):
                for agent in orchestrator.sub_agents.values():
                    if hasattr(agent, 'get_stats'):
                        sub_stats = agent.get_stats()
                        total_iterations += sub_stats.get("iterations", 0)
                        tool_calls_count += sub_stats.get("tool_calls", 0)
                        tokens_used += sub_stats.get("tokens_used", 0)
        
        # Manually build response data
        response_data = {
            "id": task.id,
            "project_id": task.project_id,
            "name": task.name,
            "description": task.description,
            "task_type": task.task_type or "agent_audit",
            "status": task.status,
            "current_phase": task.current_phase,
            "current_step": task.current_step,
            "total_files": task.total_files or 0,
            "indexed_files": task.indexed_files or 0,
            "analyzed_files": task.analyzed_files or 0,
            "total_chunks": task.total_chunks or 0,
            "total_iterations": total_iterations,
            "tool_calls_count": tool_calls_count,
            "tokens_used": tokens_used,
            "findings_count": task.findings_count or 0,
            "total_findings": task.findings_count or 0,  # Compatible fields
            "verified_count": task.verified_count or 0,
            "verified_findings": task.verified_count or 0,  # Compatible fields
            "false_positive_count": task.false_positive_count or 0,
            "critical_count": task.critical_count or 0,
            "high_count": task.high_count or 0,
            "medium_count": task.medium_count or 0,
            "low_count": task.low_count or 0,
            "quality_score": float(task.quality_score or 0.0),
            "security_score": float(task.security_score) if task.security_score is not None else None,
            "progress_percentage": progress,
            "created_at": task.created_at,
            "started_at": task.started_at,
            "completed_at": task.completed_at,
            "error_message": task.error_message,
            "audit_scope": task.audit_scope,
            "target_vulnerabilities": task.target_vulnerabilities,
            "verification_level": task.verification_level,
            "exclude_patterns": task.exclude_patterns,
            "target_files": task.target_files,
        }
        
        return AgentTaskResponse(**response_data)
    except Exception as e:
        logger.error(f"Error serializing task {task_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to serialize task data: {str(e)}")


@router.post("/{task_id}/cancel")
async def cancel_agent_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Cancel Agent Task
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")

    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="No permission to operate this task")

    if task.status in [AgentTaskStatus.COMPLETED, AgentTaskStatus.FAILED, AgentTaskStatus.CANCELLED]:
        raise HTTPException(status_code=400, detail="The task has ended and cannot be canceled")

    #  0. Immediately mark the task as canceled (cancellation check for predecessor operations)
    _cancelled_tasks.add(task_id)
    logger.info(f"[Cancel] Added task {task_id} to cancelled set")

    #  1. settings Agent cancellation sign
    runner = _running_tasks.get(task_id)
    if runner:
        runner.cancel()
        logger.info(f"[Cancel] Set cancel flag for task {task_id}")

    #  2. Pass agent_registry Cancel all children Agent
    from app.services.agent.core import agent_registry
    from app.services.agent.core.graph_controller import stop_all_agents
    try:
        # stop all Agent(including sub Agent)
        stop_result = stop_all_agents(exclude_root=False)
        logger.info(f"[Cancel] Stopped all agents: {stop_result}")
    except Exception as e:
        logger.warning(f"[Cancel] Failed to stop agents via registry: {e}")

    #  3. Forced cancellation asyncio Task, must be LLM call)
    asyncio_task = _running_asyncio_tasks.get(task_id)
    if asyncio_task and not asyncio_task.done():
        asyncio_task.cancel()
        logger.info(f"[Cancel] Cancelled asyncio task for {task_id}")

    # update status
    task.status = AgentTaskStatus.CANCELLED
    task.completed_at = datetime.now(timezone.utc)
    await db.commit()

    logger.info(f"[Cancel] Task {task_id} cancelled successfully")
    return {"message": "Task canceled", "task_id": task_id}


@router.get("/{task_id}/events")
async def stream_agent_events(
    task_id: str,
    after_sequence: int = Query(0, ge=0, description="From which serial number does it start?"),
    db: AsyncSession = Depends(get_db),
):
    current_user = deps.get_current_user()
    """
    get Agent event stream (SSE)
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    async def event_generator():
        """generate SSE event stream"""
        last_sequence = after_sequence
        poll_interval = 0.5
        max_idle = 300  # 5 Close after minutes of no events
        idle_time = 0
        
        while True:
            # Query new events
            async with async_session_factory() as session:
                result = await session.execute(
                    select(AgentEvent)
                    .where(AgentEvent.task_id == task_id)
                    .where(AgentEvent.sequence > last_sequence)
                    .order_by(AgentEvent.sequence)
                    .limit(50)
                )
                events = result.scalars().all()
                
                # Get task status
                current_task = await session.get(AgentTask, task_id)
                task_status = current_task.status if current_task else None
            
            if events:
                idle_time = 0
                for event in events:
                    last_sequence = event.sequence
                    # event_type Already a string, no need .value
                    event_type_str = str(event.event_type)
                    phase_str = str(event.phase) if event.phase else None
                    
                    data = {
                        "id": event.id,
                        "type": event_type_str,
                        "phase": phase_str,
                        "message": event.message,
                        "sequence": event.sequence,
                        "timestamp": event.created_at.isoformat() if event.created_at else None,
                        "progress_percent": event.progress_percent,
                        "tool_name": event.tool_name,
                    }
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
            else:
                idle_time += poll_interval
            
            # Check if the task is finished
            if task_status:
                # task_status May be a string or enumeration, uniformly converted to a string
                status_str = str(task_status)
                if status_str in ["completed", "failed", "cancelled"]:
                    yield f"data: {json.dumps({'type': 'task_end', 'status': status_str})}\n\n"
                    break
            
            # Check idle timeout
            if idle_time >= max_idle:
                yield f"data: {json.dumps({'type': 'timeout'})}\n\n"
                break
            
            await asyncio.sleep(poll_interval)
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.get("/{task_id}/stream")
async def stream_agent_with_thinking(
    task_id: str,
    include_thinking: bool = Query(True, description="Does it contain LLM thought process"),
    include_tool_calls: bool = Query(True, description="Whether to include tool call details"),
    after_sequence: int = Query(0, ge=0, description="From which serial number does it start?"),
    db: AsyncSession = Depends(get_db),
):
    current_user = deps.get_current_user()
    """
    Enhanced event flow (SSE)
    
    support:
    - LLM thought process Token Streaming output (Runtime only)
    - Detailed input for tool calls/output
    - Node execution status
    - discovery event
    
    Prefer using the in-memory event queue (support thinking_token),
    If the task is not running, fallback to database polling (Passing exclude patterns and target files as well as pre-initialized thinking_token Review).
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    # definition SSE format function
    def format_sse_event(event_data: Dict[str, Any]) -> str:
        """formatted as SSE event"""
        event_type = event_data.get("event_type") or event_data.get("type")
        
        # Unified fields
        if "type" not in event_data:
            event_data["type"] = event_type
            
        return f"event: {event_type}\ndata: {json.dumps(event_data, ensure_ascii=False)}\n\n"

    async def enhanced_event_generator():
        """Generate enhanced version SSE event stream"""
        # 1. Check if the task is running (memory)
        event_manager = _running_event_managers.get(task_id)
        
        if event_manager:
            logger.debug(f"Stream {task_id}: Using in-memory event manager")
            try:
                # Use EventManager Streaming interface
                # Filter options
                skip_types = set()
                if not include_thinking:
                    skip_types.update(["thinking_start", "thinking_token", "thinking_end"])
                if not include_tool_calls:
                    skip_types.update(["tool_call_start", "tool_call_input", "tool_call_output", "tool_call_end"])
                
                async for event in event_manager.stream_events(task_id, after_sequence=after_sequence):
                    event_type = event.get("event_type")
                    
                    if event_type in skip_types:
                        continue
                    
                    #  Debug: record thinking_token event
                    if event_type == "thinking_token":
                        token = event.get("metadata", {}).get("token", "")[:20]
                        logger.debug(f"Stream {task_id}: Sending thinking_token: '{token}...'")
                        
                    # Format and yield
                    yield format_sse_event(event)
                    
                    #  CRITICAL: for thinking_token add slight delay
                    # Make sure events are in different TCP Sent in packages so that the front end can process them one by one
                    # Without this delay, all token will be once read() is received in, resulting in React Batch update
                    if event_type == "thinking_token":
                        await asyncio.sleep(0.01)  # 10ms delay
                    
            except Exception as e:
                logger.error(f"In-memory stream error: {e}")
                err_data = {"type": "error", "message": str(e)}
                yield format_sse_event(err_data)
                
        else:
            logger.debug(f"Stream {task_id}: Task not running, falling back to DB polling")
            # 2. Fallback to database polling (Unable to obtain thinking_token)
            last_sequence = after_sequence
            poll_interval = 2.0  # Completed task polling can be slower
            heartbeat_interval = 15
            max_idle = 60  # 1Minutes of no event shutdown
            idle_time = 0
            last_heartbeat = 0
            
            skip_types = set()
            if not include_thinking:
                skip_types.update(["thinking_start", "thinking_token", "thinking_end"])
            
            while True:
                try:
                    async with async_session_factory() as session:
                        # Query new events
                        result = await session.execute(
                            select(AgentEvent)
                            .where(AgentEvent.task_id == task_id)
                            .where(AgentEvent.sequence > last_sequence)
                            .order_by(AgentEvent.sequence)
                            .limit(100)
                        )
                        events = result.scalars().all()
                        
                        # Get task status
                        current_task = await session.get(AgentTask, task_id)
                        task_status = current_task.status if current_task else None
                    
                    if events:
                        idle_time = 0
                        for event in events:
                            last_sequence = event.sequence
                            event_type = str(event.event_type)
                            
                            if event_type in skip_types:
                                continue
                            
                            # Build data
                            data = {
                                "id": event.id,
                                "type": event_type,
                                "phase": str(event.phase) if event.phase else None,
                                "message": event.message,
                                "sequence": event.sequence,
                                "timestamp": event.created_at.isoformat() if event.created_at else None,
                            }
                            
                            # Add details
                            if include_tool_calls and event.tool_name:
                                data["tool"] = {
                                    "name": event.tool_name,
                                    "input": event.tool_input,
                                    "output": event.tool_output,
                                    "duration_ms": event.tool_duration_ms,
                                }
                                
                            if event.event_metadata:
                                data["metadata"] = event.event_metadata
                                
                            if event.tokens_used:
                                data["tokens_used"] = event.tokens_used
                            
                            yield format_sse_event(data)
                    else:
                        idle_time += poll_interval
                        
                        # Check if it should end
                        if task_status:
                            status_str = str(task_status)
                            # If the task is completed and there are no new events, end the flow
                            if status_str in ["completed", "failed", "cancelled"]:
                                end_data = {
                                    "type": "task_end",
                                    "status": status_str,
                                    "message": f"Task completed{status_str}"
                                }
                                yield format_sse_event(end_data)
                                break
                    
                    # heartbeat
                    last_heartbeat += poll_interval
                    if last_heartbeat >= heartbeat_interval:
                        last_heartbeat = 0
                        yield format_sse_event({"type": "heartbeat", "timestamp": datetime.now(timezone.utc).isoformat()})
                    
                    # timeout
                    if idle_time >= max_idle:
                        break
                    
                    await asyncio.sleep(poll_interval)
                    
                except Exception as e:
                    logger.error(f"DB poll stream error: {e}")
                    yield format_sse_event({"type": "error", "message": str(e)})
                    break
    
    return StreamingResponse(
        enhanced_event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Type": "text/event-stream; charset=utf-8",
        }
    )


@router.get("/{task_id}/events/list", response_model=List[AgentEventResponse])
async def list_agent_events(
    task_id: str,
    after_sequence: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    get Agent event list
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")

    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")

    result = await db.execute(
        select(AgentEvent)
        .where(AgentEvent.task_id == task_id)
        .where(AgentEvent.sequence > after_sequence)
        .order_by(AgentEvent.sequence)
        .limit(limit)
    )
    events = result.scalars().all()

    #  Debug logging
    logger.debug(f"[EventsList] Task {task_id}: returning {len(events)} events (after_sequence={after_sequence})")
    if events:
        logger.debug(f"[EventsList] First event: type={events[0].event_type}, seq={events[0].sequence}")
        if len(events) > 1:
            logger.debug(f"[EventsList] Last event: type={events[-1].event_type}, seq={events[-1].sequence}")

    return events


@router.get("/{task_id}/findings", response_model=List[AgentFindingResponse])
async def list_agent_findings(
    task_id: str,
    severity: Optional[str] = None,
    verified_only: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    get Agent discovery list
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    query = select(AgentFinding).where(AgentFinding.task_id == task_id)
    
    if severity:
        try:
            sev_enum = VulnerabilitySeverity(severity)
            query = query.where(AgentFinding.severity == sev_enum)
        except ValueError:
            pass
    
    if verified_only:
        query = query.where(AgentFinding.is_verified == True)
    
    # Sort by severity
    severity_order = {
        VulnerabilitySeverity.CRITICAL: 0,
        VulnerabilitySeverity.HIGH: 1,
        VulnerabilitySeverity.MEDIUM: 2,
        VulnerabilitySeverity.LOW: 3,
        VulnerabilitySeverity.INFO: 4,
    }
    
    query = query.order_by(AgentFinding.severity, AgentFinding.created_at.desc())
    query = query.offset(skip).limit(limit)
    
    result = await db.execute(query)
    findings = result.scalars().all()
    
    return findings


@router.get("/{task_id}/summary", response_model=TaskSummaryResponse)
async def get_task_summary(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get task summary
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    # Get all findings
    result = await db.execute(
        select(AgentFinding).where(AgentFinding.task_id == task_id)
    )
    findings = result.scalars().all()
    
    # statistics
    severity_distribution = {}
    vulnerability_types = {}
    verified_count = 0
    
    for f in findings:
        # severity and vulnerability_type Already a string
        sev = str(f.severity)
        vtype = str(f.vulnerability_type)
        
        severity_distribution[sev] = severity_distribution.get(sev, 0) + 1
        vulnerability_types[vtype] = vulnerability_types.get(vtype, 0) + 1
        
        if f.is_verified:
            verified_count += 1
    
    # Calculate duration
    duration = None
    if task.started_at and task.completed_at:
        duration = int((task.completed_at - task.started_at).total_seconds())
    
    # Get completed stages
    phases_result = await db.execute(
        select(AgentEvent.phase)
        .where(AgentEvent.task_id == task_id)
        .where(AgentEvent.event_type == AgentEventType.PHASE_COMPLETE)
        .distinct()
    )
    phases = [str(p[0]) for p in phases_result.fetchall() if p[0]]
    
    return TaskSummaryResponse(
        task_id=task_id,
        status=str(task.status),  # status Already a string
        security_score=task.security_score,
        total_findings=len(findings),
        verified_findings=verified_count,
        severity_distribution=severity_distribution,
        vulnerability_types=vulnerability_types,
        duration_seconds=duration,
        phases_completed=phases,
    )


@router.patch("/{task_id}/findings/{finding_id}")
async def update_finding_status(
    task_id: str,
    finding_id: str,
    body: dict,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Update discovery status
    """
    status = body.get("status")
    if not status:
        raise HTTPException(status_code=400, detail="missing status Field")

    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")

    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="No permission to operate")

    finding = await db.get(AgentFinding, finding_id)
    if not finding or finding.task_id != task_id:
        raise HTTPException(status_code=404, detail="Found not to exist")

    VALID_FINDING_STATUSES = {
        FindingStatus.NEW, FindingStatus.ANALYZING, FindingStatus.VERIFIED,
        FindingStatus.FALSE_POSITIVE, FindingStatus.NEEDS_REVIEW,
        FindingStatus.FIXED, FindingStatus.WONT_FIX, FindingStatus.DUPLICATE,
    }
    if status not in VALID_FINDING_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status: {status}")

    finding.status = status

    await db.commit()

    return {"message": "Status updated", "finding_id": finding_id, "status": status}


# ============ Helper Functions ============

def validate_git_url(url: str) -> bool:
    """
    Verify Git URL Is it safe?
    
    Args:
        url: Git URL
        
    Returns:
        bool: URL Is it safe?
    """
    if not url:
        return False
    
    from urllib.parse import urlparse
    parsed = urlparse(url)
    
    # only allowed http, https, git, ssh Agreement
    allowed_schemes = {'http', 'https', 'git', 'ssh', 'git@'}
    if parsed.scheme and parsed.scheme not in allowed_schemes:
        return False
    
    # Check for suspicious command injection characters
    dangerous_patterns = [';', '|', '&', '$(', '`', '\n', '\r', '\t']
    for pattern in dangerous_patterns:
        if pattern in url:
            return False
    
    return True

def validate_branch_name(branch: str) -> bool:
    """
    Verify Git Is the branch name safe?
    
    Args:
        branch: branch name
        
    Returns:
        bool: Is the branch name safe?
    """
    if not branch:
        return False
    
    # Git Branch name rules: Only letters, numbers, underscores, hyphens, dots, and slashes are allowed
    # Reference: https://git-scm.com/docs/git-check-ref-format
    pattern = r'^[a-zA-Z0-9_\-\.\/]+$'
    if not re.match(pattern, branch):
        return False
    
    # Prevent path traversal
    if '..' in branch or branch.startswith('/') or branch.endswith('/'):
        return False
    
    # Limit length
    if len(branch) > 256:
        return False
    
    return True

def is_path_safe(base_path: str, target_path: str) -> bool:
    """
    Check if the target path is within the base directory (prevents path traversal)
    
    Args:
        base_path: base directory
        target_path: target path
        
    Returns:
        bool: Is the path safe?
    """
    # normalized path
    abs_base = os.path.abspath(base_path)
    abs_target = os.path.abspath(os.path.join(base_path, target_path))
    
    # Check if the target path is within the base directory
    return abs_target.startswith(abs_base + os.sep) or abs_target == abs_base

def safe_extract_zip(zip_ref: zipfile.ZipFile, extract_dir: str, task_id: str) -> None:
    """
    Safe decompression ZIP file, prevent Zip Slip attack
    
    Args:
        zip_ref: ZipFile object
        extract_dir: Unzip target directory
        task_id: Task ID(for canceling the check)
    """
    def check_cancelled():
        if is_task_cancelled(task_id):
            raise asyncio.CancelledError("Task canceled")
    
    file_list = zip_ref.namelist()
    
    # find common prefix
    if file_list:
        common_prefix = file_list[0].split('/')[0] + '/'
        
        for i, file_name in enumerate(file_list):
            if i % 50 == 0:
                check_cancelled()
            
            # remove common prefix
            if file_name.startswith(common_prefix):
                target_path = file_name[len(common_prefix):]
                if target_path:
                    full_target = os.path.join(extract_dir, target_path)
                    
                    #  Security check: prevent path traversal
                    if not is_path_safe(extract_dir, target_path):
                        logger.warning(f" Path traversal attack detected: {file_name}")
                        continue
                    
                    if file_name.endswith('/'):
                        os.makedirs(full_target, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(full_target), exist_ok=True)
                        with zip_ref.open(file_name) as src, open(full_target, 'wb') as dst:
                            dst.write(src.read())

async def _get_project_root(
    project: Project,
    task_id: str,
    branch_name: Optional[str] = None,
    github_token: Optional[str] = None,
    gitlab_token: Optional[str] = None,
    gitea_token: Optional[str] = None,  #  New
    ssh_private_key: Optional[str] = None,  #  New:SSHPrivate key (forSSHcertification)
    event_emitter: Optional[Any] = None,  #  New: Used to send real-time logs
) -> str:
    """
    Get the project root directory

    Two project types are supported:
    - ZIP Project: Unzip ZIP file to temporary directory
    - Warehouse project: Clone the warehouse to a temporary directory

    Args:
        project: Project object
        task_id: TaskID
        branch_name: Branch name (used by warehouse projects, takes precedence over project.default_branch)
        github_token: GitHub Access token (for private repository)
        gitlab_token: GitLab Access token (for private repository)
        gitea_token: Gitea Access token (for private repository)
        ssh_private_key: SSHPrivate key (forSSHcertification)
        event_emitter: Event sender (for sending real-time logs)

    Returns:
        Project root directory path

    Raises:
        RuntimeError: Priority, the larger the number, the higher the priority.
    """
    import zipfile
    import subprocess
    import shutil
    from urllib.parse import urlparse, urlunparse

    # Helper function: send event
    async def emit(message: str, level: str = "info"):
        if event_emitter:
            if level == "info":
                await event_emitter.emit_info(message)
            elif level == "warning":
                await event_emitter.emit_warning(message)
            elif level == "error":
                await event_emitter.emit_error(message)

    #  Helper function: check cancellation status
    def check_cancelled():
        if is_task_cancelled(task_id):
            raise asyncio.CancelledError("Task canceled")

    base_path = f"/tmp/deepaudit/{task_id}"

    # Make sure the directory exists and is empty
    if os.path.exists(base_path):
        shutil.rmtree(base_path)
    os.makedirs(base_path, exist_ok=True)

    #  Check for cancellation before starting any operation
    check_cancelled()

    # Processed according to project type
    if project.source_type == "zip":
        #  ZIP Project: Unzip ZIP File
        check_cancelled()  #  Check before decompression
        await emit(f" Unzipping project files...")
        from app.services.zip_storage import load_project_zip

        zip_path = await load_project_zip(project.id)

        if zip_path and os.path.exists(zip_path):
            try:
                check_cancelled()  #  Check again before decompressing
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    #  Decompress files one by one, support canceling the check
                    #  Security Fix: Use safe_extract_zip substitute extract, prevent Zip Slip and soft link attacks
                    safe_extract_zip(zip_ref, base_path, task_id)
                logger.info(f" Extracted ZIP project {project.id} to {base_path}")
                await emit(f" ZIP File decompression completed")
            except Exception as e:
                logger.error(f"Failed to extract ZIP {zip_path}: {e}")
                await emit(f" Decompression failed: {e}", "error")
                raise RuntimeError(f"Unable to unzip project file: {e}")
        else:
            logger.warning(f" ZIP file not found for project {project.id}")
            await emit(f" ZIP File does not exist", "error")
            raise RuntimeError(f"Project ZIP File does not exist: {project.id}")

    elif project.source_type == "repository" and project.repository_url:
        #  Warehouse project: priority use ZIP Download (faster and more stable),git clone as a fallback
        repo_url = project.repository_url
        repo_type = project.repository_type or "other"

        #  Security Verification: Check Git URL Is it safe?
        if not validate_git_url(repo_url):
            logger.error(f" Invalid Git URL: {repo_url}")
            await emit(f" Invalid warehouse URL", "error")
            raise RuntimeError(f"Invalid warehouse URL: {repo_url}")

        await emit(f" Increment: {repo_url}")

        # Check whether it isSSH URL(SSHLink is not supportedZIPDownload)
        is_ssh_url = GitSSHOperations.is_ssh_url(repo_url)

        # Parse warehouse URL get owner/repo
        parsed = urlparse(repo_url)
        path_parts = parsed.path.strip('/').replace('.git', '').split('/')
        if len(path_parts) >= 2:
            owner, repo = path_parts[0], path_parts[1]
        else:
            owner, repo = None, None

        # Build branch attempt order
        branches_to_try = []
        if branch_name:
            #  Security verification: Check whether the branch name is safe
            if not validate_branch_name(branch_name):
                logger.error(f" Invalid branch name: {branch_name}")
                await emit(f" Invalid branch name", "error")
                raise RuntimeError(f"Invalid branch name: {branch_name}")
            branches_to_try.append(branch_name)
        if project.default_branch and project.default_branch not in branches_to_try:
            #  Security verification: Check if the default branch name is safe
            if validate_branch_name(project.default_branch):
                branches_to_try.append(project.default_branch)
        for common_branch in ["main", "master"]:
            if common_branch not in branches_to_try:
                branches_to_try.append(common_branch)

        download_success = False
        last_error = ""

        # ============ Plan1: priority use ZIP Download (faster and more stable)============
        # SSHSkip the link directlyZIPDownload, usegit clone
        if is_ssh_url:
            logger.info(f"detectedSSH URL, skipZIPDownload and use directlyGitclone")
            await emit(f" detectedSSHauthenticate, useGitclone...")

        if owner and repo and not is_ssh_url:
            import httpx

            for branch in branches_to_try:
                check_cancelled()

                # Clean directory
                if os.path.exists(base_path) and os.listdir(base_path):
                    shutil.rmtree(base_path)
                os.makedirs(base_path, exist_ok=True)

                # build ZIP Download URL
                if repo_type == "github" or "github.com" in repo_url:
                    # GitHub ZIP Download URL
                    zip_url = f"https://github.com/{owner}/{repo}/archive/refs/heads/{branch}.zip"
                    headers = {}
                    if github_token:
                        headers["Authorization"] = f"token {github_token}"
                elif repo_type == "gitlab" or "gitlab" in repo_url:
                    # GitLab ZIP Download URL(need to owner/repo carry out URL encoding)
                    import urllib.parse
                    project_path = urllib.parse.quote(f"{owner}/{repo}", safe='')
                    gitlab_host = parsed.netloc
                    zip_url = f"https://{gitlab_host}/api/v4/projects/{project_path}/repository/archive.zip?sha={branch}"
                    headers = {}
                    if gitlab_token:
                        headers["PRIVATE-TOKEN"] = gitlab_token
                else:
                    # Other platforms, skip ZIP Download
                    break

                logger.info(f" try download ZIP Archive (branch: {branch})...")
                await emit(f" try download ZIP Archive (branch: {branch})")

                try:
                    zip_temp_path = f"/tmp/repo_{task_id}_{branch}.zip"

                    async def download_zip():
                        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
                            resp = await client.get(zip_url, headers=headers)
                            if resp.status_code == 200:
                                with open(zip_temp_path, 'wb') as f:
                                    f.write(resp.content)
                                return True, None
                            else:
                                return False, f"HTTP {resp.status_code}"

                    # Use cancel check loop
                    download_task = asyncio.create_task(download_zip())
                    while not download_task.done():
                        check_cancelled()
                        try:
                            success, error = await asyncio.wait_for(asyncio.shield(download_task), timeout=1.0)
                            break
                        except asyncio.TimeoutError:
                            continue

                    if download_task.done():
                        success, error = download_task.result()

                    if success and os.path.exists(zip_temp_path):
                        # Unzip ZIP
                        check_cancelled()
                        with zipfile.ZipFile(zip_temp_path, 'r') as zip_ref:
                            #  Use safe decompression functions to prevent Zip Slip attack
                            safe_extract_zip(zip_ref, base_path, task_id)

                        # Clean temporary files
                        os.remove(zip_temp_path)
                        logger.info(f" ZIP Download successful (branch: {branch})")
                        await emit(f" Warehouse obtained successfully (ZIPDownload, branch: {branch})")
                        download_success = True
                        break
                    else:
                        last_error = error or "Download failed"
                        logger.warning(f"ZIP Download failed (branch {branch}): {last_error}")
                        await emit(f" ZIP Download failed, try other branches...", "warning")
                        # Clean temporary files
                        if os.path.exists(zip_temp_path):
                            os.remove(zip_temp_path)

                except asyncio.CancelledError:
                    logger.info(f"[Cancel] ZIP download cancelled for task {task_id}")
                    raise
                except Exception as e:
                    last_error = str(e)
                    logger.warning(f"ZIP Download exception (branch {branch}): {e}")
                    await emit(f" ZIP Download exception: {str(e)[:50]}...", "warning")

        # ============ Plan2: Fallback to git clone ============
        if not download_success:
            if is_ssh_url:
                # SSHUse the link directlygit clone, no"failed"
                pass  # Already output the prompt above
            else:
                await emit(f" ZIP Download failed, fallback to Git clone...")
                logger.info("ZIP download failed, falling back to git clone")

            # Check git Is it available
            try:
                git_check = subprocess.run(
                    ["git", "--version"],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                if git_check.returncode != 0:
                    await emit(f" Git Not installed", "error")
                    raise RuntimeError("Git Not installed, unable to clone the repository.")
            except FileNotFoundError:
                await emit(f" Git Not installed", "error")
                raise RuntimeError("Git Not installed, unable to clone the repository.")
            except subprocess.TimeoutExpired:
                await emit(f" Git Detect timeout", "error")
                raise RuntimeError("Git Detect timeout")

            # Build with certification URL
            auth_url = repo_url
            if repo_type == "github" and github_token:
                auth_url = urlunparse((
                    parsed.scheme,
                    f"{github_token}@{parsed.netloc}",
                    parsed.path,
                    parsed.params,
                    parsed.query,
                    parsed.fragment
                ))
                await emit(f" Use GitHub Token Certification")
            elif repo_type == "gitlab" and gitlab_token:
                auth_url = urlunparse((
                    parsed.scheme,
                    f"oauth2:{gitlab_token}@{parsed.netloc}",
                    parsed.path,
                    parsed.params,
                    parsed.query,
                    parsed.fragment
                ))
                await emit(f" Use GitLab Token Certification")
            elif repo_type == "gitea" and gitea_token:
                auth_url = urlunparse((
                    parsed.scheme,
                    f"{gitea_token}@{parsed.netloc}",
                    parsed.path,
                    parsed.params,
                    parsed.query,
                    parsed.fragment
                ))
                await emit(f" Use Gitea Token Certification")
            elif is_ssh_url and ssh_private_key:
                await emit(f" Use SSH Key Certification")
                
            for branch in branches_to_try:
                check_cancelled()

                if os.path.exists(base_path) and os.listdir(base_path):
                    shutil.rmtree(base_path)
                    os.makedirs(base_path, exist_ok=True)

                logger.info(f" Try cloning the branch: {branch}")
                await emit(f" Try cloning the branch: {branch}")

                try:
                    # SSH URLUseGitSSHOperations(SupportSSHKey authentication)
                    if is_ssh_url and ssh_private_key:
                        async def run_ssh_clone():
                            return await asyncio.to_thread(
                                GitSSHOperations.clone_repo_with_ssh,
                                repo_url, ssh_private_key, base_path, branch
                            )

                        clone_task = asyncio.create_task(run_ssh_clone())
                        while not clone_task.done():
                            check_cancelled()
                            try:
                                result = await asyncio.wait_for(asyncio.shield(clone_task), timeout=1.0)
                                break
                            except asyncio.TimeoutError:
                                continue

                        if clone_task.done():
                            result = clone_task.result()

                        # GitSSHOperationsReturn dictionary format
                        if result.get('success'):
                            logger.info(f" Git Cloning successful (SSH, branch: {branch})")
                            await emit(f" Warehouse obtained successfully (SSHclone, branch: {branch})")
                            download_success = True
                            break
                        else:
                            last_error = result.get('message', 'unknown error')
                            logger.warning(f"SSHCloning failed (branch {branch}): {last_error[:200]}")
                            await emit(f" branch {branch} SSHCloning failed...", "warning")
                    else:
                        # HTTPS URLUse standardsgit clone
                        async def run_clone():
                            return await asyncio.to_thread(
                                subprocess.run,
                                ["git", "clone", "--depth", "1", "--branch", branch, auth_url, base_path],
                                capture_output=True,
                                text=True,
                                timeout=120,
                            )

                        clone_task = asyncio.create_task(run_clone())
                        while not clone_task.done():
                            check_cancelled()
                            try:
                                result = await asyncio.wait_for(asyncio.shield(clone_task), timeout=1.0)
                                break
                            except asyncio.TimeoutError:
                                continue

                        if clone_task.done():
                            result = clone_task.result()

                        if result.returncode == 0:
                            logger.info(f" Git Cloning successful (branch: {branch})")
                            await emit(f" Warehouse obtained successfully (Gitclone, branch: {branch})")
                            download_success = True
                            break
                        else:
                            last_error = result.stderr
                            logger.warning(f"Cloning failed (branch {branch}): {last_error[:200]}")
                            await emit(f" branch {branch} Cloning failed...", "warning")
                except subprocess.TimeoutExpired:
                    last_error = f"clone branch {branch} timeout"
                    logger.warning(last_error)
                    await emit(f" branch {branch} Clone timeout...", "warning")
                except asyncio.CancelledError:
                    logger.info(f"[Cancel] Git clone cancelled for task {task_id}")
                    raise

            # Try the default branch
            if not download_success:
                check_cancelled()
                await emit(f" Try using the default branch of the repository...")

                if os.path.exists(base_path) and os.listdir(base_path):
                    shutil.rmtree(base_path)
                    os.makedirs(base_path, exist_ok=True)

                try:
                    # SSH URLUseGitSSHOperations(no branch specified)
                    if is_ssh_url and ssh_private_key:
                        async def run_default_ssh_clone():
                            return await asyncio.to_thread(
                                GitSSHOperations.clone_repo_with_ssh,
                                repo_url, ssh_private_key, base_path, branch
                            )

                        clone_task = asyncio.create_task(run_default_ssh_clone())
                        while not clone_task.done():
                            check_cancelled()
                            try:
                                result = await asyncio.wait_for(asyncio.shield(clone_task), timeout=1.0)
                                break
                            except asyncio.TimeoutError:
                                continue

                        if clone_task.done():
                            result = clone_task.result()

                        if result.get('success'):
                            logger.info(f" Git Cloning successful (SSH, Default branch)")
                            await emit(f" Warehouse obtained successfully (SSHclone, Default branch)")
                            download_success = True
                        else:
                            last_error = result.get('message', 'unknown error')
                    else:
                        # HTTPS URLUse standardsgit clone
                        async def run_default_clone():
                            return await asyncio.to_thread(
                                subprocess.run,
                                ["git", "clone", "--depth", "1", auth_url, base_path],
                                capture_output=True,
                                text=True,
                                timeout=120,
                            )

                        clone_task = asyncio.create_task(run_default_clone())
                        while not clone_task.done():
                            check_cancelled()
                            try:
                                result = await asyncio.wait_for(asyncio.shield(clone_task), timeout=1.0)
                                break
                            except asyncio.TimeoutError:
                                continue

                        if clone_task.done():
                            result = clone_task.result()

                        if result.returncode == 0:
                            logger.info(f" Git Cloning successful (Default branch)")
                            await emit(f" Warehouse obtained successfully (Gitclone, Default branch)")
                            download_success = True
                        else:
                            last_error = result.stderr
                except subprocess.TimeoutExpired:
                    last_error = "Clone timeout"
                except asyncio.CancelledError:
                    logger.info(f"[Cancel] Git clone cancelled for task {task_id}")
                    raise

        if not download_success:
            # Analyze the cause of the error
            error_msg = "Failed to clone repository"
            if "Authentication failed" in last_error or "401" in last_error:
                error_msg = "Authentication failed, please check GitHub/GitLab Token Configuration"
            elif "not found" in last_error.lower() or "404" in last_error:
                error_msg = "The warehouse does not exist or has no access rights"
            elif "Could not resolve host" in last_error:
                error_msg = "Unable to resolve hostname, please check your network connection"
            elif "Permission denied" in last_error or "403" in last_error:
                error_msg = "No access rights, please check the warehouse permissions or Token"
            else:
                error_msg = f"Failed to clone repository: {last_error[:200]}"

            logger.error(f" {error_msg}")
            await emit(f" {error_msg}", "error")
            raise RuntimeError(error_msg)

    # Verify directory is not empty
    if not os.listdir(base_path):
        await emit(f" Project directory is empty", "error")
        raise RuntimeError(f"The project directory is empty, it may be a clone/Decompression failed: {base_path}")

    #  Smart detection: If there is only one subdirectory after decompression (common in ZIP file),
    # then use that subdirectory as the real project root directory
    # For example:/tmp/deepaudit/UUID/PHP-Project/ -> Return /tmp/deepaudit/UUID/PHP-Project
    items = os.listdir(base_path)
    # filter out macOS produced __MACOSX Directories and hidden files
    real_items = [item for item in items if not item.startswith('__') and not item.startswith('.')]
    
    if len(real_items) == 1:
        single_item_path = os.path.join(base_path, real_items[0])
        if os.path.isdir(single_item_path):
            logger.info(f" Detect single-level nested directories and automatically adjust the project root directory: {base_path} -> {single_item_path}")
            await emit(f" Nested directories are detected and automatically adjusted to: {real_items[0]}")
            base_path = single_item_path

    await emit(f" Project is ready: {base_path}")
    return base_path


# ============ Agent Tree API ============

class AgentTreeNodeResponse(BaseModel):
    """Agent tree node response"""
    id: str
    agent_id: str
    agent_name: str
    agent_type: str
    parent_agent_id: Optional[str] = None
    depth: int = 0
    task_description: Optional[str] = None
    knowledge_modules: Optional[List[str]] = None
    status: str = "created"
    result_summary: Optional[str] = None
    findings_count: int = 0
    iterations: int = 0
    tokens_used: int = 0
    tool_calls: int = 0
    duration_ms: Optional[int] = None
    children: List["AgentTreeNodeResponse"] = []
    
    class Config:
        from_attributes = True


class AgentTreeResponse(BaseModel):
    """Agent tree response"""
    task_id: str
    root_agent_id: Optional[str] = None
    total_agents: int = 0
    running_agents: int = 0
    completed_agents: int = 0
    failed_agents: int = 0
    total_findings: int = 0
    nodes: List[AgentTreeNodeResponse] = []


@router.get("/{task_id}/agent-tree", response_model=AgentTreeResponse)
async def get_agent_tree(
    task_id: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get the task Agent tree structure
    
    Return to news Agent The complete structure of the tree, including:
    - all Agent node
    - father-son relationship
    - Execution status
    - Discover statistics
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    # Try to get from memory Agent Tree (running tasks)
    runner = _running_tasks.get(task_id)
    logger.debug(f"[AgentTree API] task_id={task_id}, runner exists={runner is not None}")
    
    if runner:
        from app.services.agent.core import agent_registry
        
        tree = agent_registry.get_agent_tree()
        stats = agent_registry.get_statistics()
        logger.debug(f"[AgentTree API] tree nodes={len(tree.get('nodes', {}))}, root={tree.get('root_agent_id')}")
        logger.debug(f"[AgentTree API] Node details: {list(tree.get('nodes', {}).keys())}")
        
        #  get root agent ID, used to determine whether it is Orchestrator
        root_agent_id = tree.get("root_agent_id")
        
        # Build node list
        nodes = []
        for agent_id, node_data in tree.get("nodes", {}).items():
            #  from Agent Instance to get real-time statistics
            iterations = 0
            tool_calls = 0
            tokens_used = 0
            findings_count = 0
            
            agent_instance = agent_registry.get_agent(agent_id)
            if agent_instance and hasattr(agent_instance, 'get_stats'):
                agent_stats = agent_instance.get_stats()
                iterations = agent_stats.get("iterations", 0)
                tool_calls = agent_stats.get("tool_calls", 0)
                tokens_used = agent_stats.get("tokens_used", 0)
            
            #  FIX: for Orchestrator (root agent), use task of findings_count
            # Build execution commands based on language findings total
            if agent_id == root_agent_id:
                findings_count = task.findings_count or 0
            else:
                # Get the number of discoveries from the results (for sub agent)
                if node_data.get("result"):
                    result = node_data.get("result", {})
                    findings_count = len(result.get("findings", []))
            
            nodes.append(AgentTreeNodeResponse(
                id=node_data.get("id", agent_id),
                agent_id=agent_id,
                agent_name=node_data.get("name", "Unknown"),
                agent_type=node_data.get("type", "unknown"),
                parent_agent_id=node_data.get("parent_id"),
                task_description=node_data.get("task"),
                knowledge_modules=node_data.get("knowledge_modules", []),
                status=node_data.get("status", "unknown"),
                findings_count=findings_count,
                iterations=iterations,
                tool_calls=tool_calls,
                tokens_used=tokens_used,
                children=[],
            ))
        
        #  Use task.findings_count as total_findings, to ensure consistency
        return AgentTreeResponse(
            task_id=task_id,
            root_agent_id=root_agent_id,
            total_agents=stats.get("total", 0),
            running_agents=stats.get("running", 0),
            completed_agents=stats.get("completed", 0),
            failed_agents=stats.get("failed", 0),
            total_findings=task.findings_count or 0,
            nodes=nodes,
        )
    
    # Get from database (completed tasks)
    from app.models.agent_task import AgentTreeNode
    
    result = await db.execute(
        select(AgentTreeNode)
        .where(AgentTreeNode.task_id == task_id)
        .order_by(AgentTreeNode.depth, AgentTreeNode.created_at)
    )
    db_nodes = result.scalars().all()
    
    if not db_nodes:
        return AgentTreeResponse(
            task_id=task_id,
            nodes=[],
        )
    
    # Build response
    nodes = []
    root_id = None
    running = 0
    completed = 0
    failed = 0
    
    for node in db_nodes:
        if node.parent_agent_id is None:
            root_id = node.agent_id
        
        if node.status == "running":
            running += 1
        elif node.status == "completed":
            completed += 1
        elif node.status == "failed":
            failed += 1
        
        #  FIX: for Orchestrator (root agent), use task of findings_count
        # Build execution commands based on language findings total
        if node.parent_agent_id is None:
            # Root agent uses task's total findings
            node_findings_count = task.findings_count or 0
        else:
            node_findings_count = node.findings_count or 0
        
        nodes.append(AgentTreeNodeResponse(
            id=node.id,
            agent_id=node.agent_id,
            agent_name=node.agent_name,
            agent_type=node.agent_type,
            parent_agent_id=node.parent_agent_id,
            depth=node.depth,
            task_description=node.task_description,
            knowledge_modules=node.knowledge_modules,
            status=node.status,
            result_summary=node.result_summary,
            findings_count=node_findings_count,
            iterations=node.iterations or 0,
            tokens_used=node.tokens_used or 0,
            tool_calls=node.tool_calls or 0,
            duration_ms=node.duration_ms,
            children=[],
        ))
    
    #  Use task.findings_count as total_findings, to ensure consistency
    return AgentTreeResponse(
        task_id=task_id,
        root_agent_id=root_id,
        total_agents=len(nodes),
        running_agents=running,
        completed_agents=completed,
        failed_agents=failed,
        total_findings=task.findings_count or 0,
        nodes=nodes,
    )


# ============ Checkpoint API ============

class CheckpointResponse(BaseModel):
    """checkpoint response"""
    id: str
    agent_id: str
    agent_name: str
    agent_type: str
    iteration: int
    status: str
    total_tokens: int = 0
    tool_calls: int = 0
    findings_count: int = 0
    checkpoint_type: str = "auto"
    checkpoint_name: Optional[str] = None
    created_at: Optional[str] = None
    
    class Config:
        from_attributes = True


@router.get("/{task_id}/checkpoints", response_model=List[CheckpointResponse])
async def list_checkpoints(
    task_id: str,
    agent_id: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get a list of checkpoints for a task
    
    Used for:
    - View execution history
    - status recovery
    - Debugging analysis
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    from app.models.agent_task import AgentCheckpoint
    
    query = select(AgentCheckpoint).where(AgentCheckpoint.task_id == task_id)
    
    if agent_id:
        query = query.where(AgentCheckpoint.agent_id == agent_id)
    
    query = query.order_by(AgentCheckpoint.created_at.desc()).limit(limit)
    
    result = await db.execute(query)
    checkpoints = result.scalars().all()
    
    return [
        CheckpointResponse(
            id=cp.id,
            agent_id=cp.agent_id,
            agent_name=cp.agent_name,
            agent_type=cp.agent_type,
            iteration=cp.iteration,
            status=cp.status,
            total_tokens=cp.total_tokens or 0,
            tool_calls=cp.tool_calls or 0,
            findings_count=cp.findings_count or 0,
            checkpoint_type=cp.checkpoint_type or "auto",
            checkpoint_name=cp.checkpoint_name,
            created_at=cp.created_at.isoformat() if cp.created_at else None,
        )
        for cp in checkpoints
    ]


@router.get("/{task_id}/checkpoints/{checkpoint_id}")
async def get_checkpoint_detail(
    task_id: str,
    checkpoint_id: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get checkpoint details
    
    return complete Agent status data
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    from app.models.agent_task import AgentCheckpoint
    
    checkpoint = await db.get(AgentCheckpoint, checkpoint_id)
    if not checkpoint or checkpoint.task_id != task_id:
        raise HTTPException(status_code=404, detail="Checkpoint does not exist")
    
    # Parse status data
    state_data = {}
    if checkpoint.state_data:
        try:
            state_data = json.loads(checkpoint.state_data)
        except json.JSONDecodeError:
            pass
    
    return {
        "id": checkpoint.id,
        "task_id": checkpoint.task_id,
        "agent_id": checkpoint.agent_id,
        "agent_name": checkpoint.agent_name,
        "agent_type": checkpoint.agent_type,
        "parent_agent_id": checkpoint.parent_agent_id,
        "iteration": checkpoint.iteration,
        "status": checkpoint.status,
        "total_tokens": checkpoint.total_tokens,
        "tool_calls": checkpoint.tool_calls,
        "findings_count": checkpoint.findings_count,
        "checkpoint_type": checkpoint.checkpoint_type,
        "checkpoint_name": checkpoint.checkpoint_name,
        "state_data": state_data,
        "metadata": checkpoint.checkpoint_metadata,
        "created_at": checkpoint.created_at.isoformat() if checkpoint.created_at else None,
    }


# ============ Report Generation API ============

@router.get("/{task_id}/report")
async def generate_audit_report(
    task_id: str,
    format: str = Query("markdown", regex="^(markdown|json)$"),
    db: AsyncSession = Depends(get_db),
):
    current_user = deps.get_current_user()
    """
    Generate audit report
    
    support Markdown and JSON Try a smaller scope of operations
    """
    task = await db.get(AgentTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task does not exist")
    
    project = await db.get(Project, task.project_id)
    if not project or project.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Don't have permission to access this task")
    
    # Get all findings for this task
    findings = await db.execute(
        select(AgentFinding)
        .where(AgentFinding.task_id == task_id)
        .order_by(
            case(
                (AgentFinding.severity == 'critical', 1),
                (AgentFinding.severity == 'high', 2),
                (AgentFinding.severity == 'medium', 3),
                (AgentFinding.severity == 'low', 4),
                else_=5
            ),
            AgentFinding.created_at.desc()
        )
    )
    findings = findings.scalars().all()
    
    #  Helper function to normalize severity for comparison (case-insensitive)
    def normalize_severity(sev: str) -> str:
        return str(sev).lower().strip() if sev else ""
    
    # Log findings for debugging
    logger.info(f"[Report] Task {task_id}: Found {len(findings)} findings from database")
    if findings:
        for i, f in enumerate(findings[:3]):  # Log first 3
            logger.debug(f"[Report] Finding {i+1}: severity='{f.severity}', title='{f.title[:50] if f.title else 'N/A'}'")
    
    if format == "json":
        # Enhanced JSON report with full metadata
        return {
            "report_metadata": {
                "task_id": task.id,
                "project_id": task.project_id,
                "project_name": project.name,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "task_status": task.status,
                "duration_seconds": int((task.completed_at - task.started_at).total_seconds()) if task.completed_at and task.started_at else None,
            },
            "summary": {
                "security_score": task.security_score,
                "total_files_analyzed": task.analyzed_files,
                "total_findings": len(findings),
                "verified_findings": sum(1 for f in findings if f.is_verified),
                "severity_distribution": {
                    "critical": sum(1 for f in findings if normalize_severity(f.severity) == 'critical'),
                    "high": sum(1 for f in findings if normalize_severity(f.severity) == 'high'),
                    "medium": sum(1 for f in findings if normalize_severity(f.severity) == 'medium'),
                    "low": sum(1 for f in findings if normalize_severity(f.severity) == 'low'),
                },
                "agent_metrics": {
                    "total_iterations": task.total_iterations,
                    "tool_calls": task.tool_calls_count,
                    "tokens_used": task.tokens_used,
                }
            },
            "findings": [
                {
                    "id": f.id,
                    "title": f.title,
                    "severity": f.severity,
                    "vulnerability_type": f.vulnerability_type,
                    "description": f.description,
                    "file_path": f.file_path,
                    "line_start": f.line_start,
                    "line_end": f.line_end,
                    "code_snippet": f.code_snippet,
                    "is_verified": f.is_verified,
                    "has_poc": f.has_poc,
                    "poc_code": f.poc_code,
                    "poc_description": f.poc_description,
                    "poc_steps": f.poc_steps,
                    "confidence": f.ai_confidence,
                    "suggestion": f.suggestion,
                    "fix_code": f.fix_code,
                    "created_at": f.created_at.isoformat() if f.created_at else None,
                } for f in findings
            ]
        }

    # Generate Enhanced Markdown Report
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Calculate statistics
    total = len(findings)
    critical = sum(1 for f in findings if normalize_severity(f.severity) == 'critical')
    high = sum(1 for f in findings if normalize_severity(f.severity) == 'high')
    medium = sum(1 for f in findings if normalize_severity(f.severity) == 'medium')
    low = sum(1 for f in findings if normalize_severity(f.severity) == 'low')
    verified = sum(1 for f in findings if f.is_verified)
    with_poc = sum(1 for f in findings if f.has_poc)

    # Calculate duration
    duration_str = "N/A"
    if task.completed_at and task.started_at:
        duration = (task.completed_at - task.started_at).total_seconds()
        if duration >= 3600:
            duration_str = f"{duration / 3600:.1f} hours"
        elif duration >= 60:
            duration_str = f"{duration / 60:.1f} minutes"
        else:
            duration_str = f"{int(duration)} seconds"

    md_lines = []

    # Header
    md_lines.append("# BlueWhale Security audit report")
    md_lines.append("")
    md_lines.append("---")
    md_lines.append("")

    # Report Info
    md_lines.append("## Report information")
    md_lines.append("")
    md_lines.append(f"| Properties | content |")
    md_lines.append(f"|----------|-------|")
    md_lines.append(f"| **Project name** | {project.name} |")
    md_lines.append(f"| **Task ID** | `{task.id[:8]}...` |")
    md_lines.append(f"| **Generation time** | {timestamp} |")
    md_lines.append(f"| **Task status** | {task.status.upper()} |")
    md_lines.append(f"| **Time consuming** | {duration_str} |")
    md_lines.append("")

    # Executive Summary
    md_lines.append("## executive summary")
    md_lines.append("")

    score = task.security_score
    if score is not None:
        if score >= 80:
            score_assessment = "good - A small amount of optimization is recommended"
            score_icon = "Pass"
        elif score >= 60:
            score_assessment = "medium - There are several issues that require attention"
            score_icon = "warning"
        else:
            score_assessment = "serious - Needs immediate repair"
            score_icon = "failed"
        md_lines.append(f"**safety score: {int(score)}/100** [{score_icon}]")
        md_lines.append(f"*{score_assessment}*")
    else:
        md_lines.append("**safety score:** Not calculated")
    md_lines.append("")

    # Findings Summary
    md_lines.append("### Vulnerability discovery overview")
    md_lines.append("")
    md_lines.append(f"| Severity | Quantity | Verified |")
    md_lines.append(f"|----------|-------|----------|")
    if critical > 0:
        md_lines.append(f"| **serious (CRITICAL)** | {critical} | {sum(1 for f in findings if normalize_severity(f.severity) == 'critical' and f.is_verified)} |")
    if high > 0:
        md_lines.append(f"| **high risk (HIGH)** | {high} | {sum(1 for f in findings if normalize_severity(f.severity) == 'high' and f.is_verified)} |")
    if medium > 0:
        md_lines.append(f"| **medium risk (MEDIUM)** | {medium} | {sum(1 for f in findings if normalize_severity(f.severity) == 'medium' and f.is_verified)} |")
    if low > 0:
        md_lines.append(f"| **low risk (LOW)** | {low} | {sum(1 for f in findings if normalize_severity(f.severity) == 'low' and f.is_verified)} |")
    md_lines.append(f"| **total** | {total} | {verified} |")
    md_lines.append("")

    # Audit Metrics
    md_lines.append("### Audit indicators")
    md_lines.append("")
    md_lines.append(f"- **Number of files analyzed:** {task.analyzed_files} / {task.total_files}")
    md_lines.append(f"- **Agent Number of iterations:** {task.total_iterations}")
    md_lines.append(f"- **Number of tool calls:** {task.tool_calls_count}")
    md_lines.append(f"- **Token consume:** {task.tokens_used:,}")
    if with_poc > 0:
        md_lines.append(f"- **generated PoC:** {with_poc}")
    md_lines.append("")

    # Detailed Findings
    if not findings:
        md_lines.append("## Vulnerability details")
        md_lines.append("")
        md_lines.append("*No security vulnerabilities were identified during this audit.*")
        md_lines.append("")
    else:
        # Group findings by severity
        severity_map = {
            'critical': 'serious (Critical)',
            'high': 'high risk (High)',
            'medium': 'medium risk (Medium)',
            'low': 'low risk (Low)'
        }
        
        for severity_level, severity_name in severity_map.items():
            severity_findings = [f for f in findings if normalize_severity(f.severity) == severity_level]
            if not severity_findings:
                continue

            md_lines.append(f"## {severity_name} loopholes")
            md_lines.append("")

            for i, f in enumerate(severity_findings, 1):
                verified_badge = "[Verified]" if f.is_verified else "[Not verified]"
                poc_badge = " [Contains PoC]" if f.has_poc else ""

                md_lines.append(f"### {severity_level.upper()}-{i}: {f.title}")
                md_lines.append("")
                md_lines.append(f"**{verified_badge}**{poc_badge} | Type: `{f.vulnerability_type}`")
                md_lines.append("")

                if f.file_path:
                    location = f"`{f.file_path}"
                    if f.line_start:
                        location += f":{f.line_start}"
                        if f.line_end and f.line_end != f.line_start:
                            location += f"-{f.line_end}"
                    location += "`"
                    md_lines.append(f"**location:** {location}")
                    md_lines.append("")

                if f.ai_confidence:
                    md_lines.append(f"**AI Confidence:** {int(f.ai_confidence * 100)}%")
                    md_lines.append("")

                if f.description:
                    md_lines.append("**Vulnerability description:**")
                    md_lines.append("")
                    md_lines.append(f.description)
                    md_lines.append("")

                if f.code_snippet:
                    #  v2.1: Enhance language detection to avoid default python Flag error
                    lang = "text"  # Used by default text rather than python
                    if f.file_path:
                        ext = f.file_path.split('.')[-1].lower()
                        lang_map = {
                            # Python
                            'py': 'python', 'pyw': 'python', 'pyi': 'python',
                            # JavaScript/TypeScript
                            'js': 'javascript', 'mjs': 'javascript', 'cjs': 'javascript',
                            'ts': 'typescript', 'mts': 'typescript',
                            'jsx': 'jsx', 'tsx': 'tsx',
                            # Web
                            'html': 'html', 'htm': 'html',
                            'css': 'css', 'scss': 'scss', 'sass': 'sass', 'less': 'less',
                            'vue': 'vue', 'svelte': 'svelte',
                            # Backend
                            'java': 'java', 'kt': 'kotlin', 'kts': 'kotlin',
                            'go': 'go', 'rs': 'rust',
                            'rb': 'ruby', 'erb': 'erb',
                            'php': 'php', 'phtml': 'php',
                            # C-family
                            'c': 'c', 'h': 'c',
                            'cpp': 'cpp', 'cc': 'cpp', 'cxx': 'cpp', 'hpp': 'cpp',
                            'cs': 'csharp',
                            # Shell/Script
                            'sh': 'bash', 'bash': 'bash', 'zsh': 'zsh',
                            'ps1': 'powershell', 'psm1': 'powershell',
                            # Config
                            'json': 'json', 'yaml': 'yaml', 'yml': 'yaml',
                            'toml': 'toml', 'ini': 'ini', 'cfg': 'ini',
                            'xml': 'xml', 'xhtml': 'xml',
                            # Database
                            'sql': 'sql',
                            # Other
                            'md': 'markdown', 'markdown': 'markdown',
                            'sol': 'solidity',
                            'swift': 'swift',
                            'r': 'r', 'R': 'r',
                            'lua': 'lua',
                            'pl': 'perl', 'pm': 'perl',
                            'ex': 'elixir', 'exs': 'elixir',
                            'erl': 'erlang',
                            'hs': 'haskell',
                            'scala': 'scala', 'sc': 'scala',
                            'clj': 'clojure', 'cljs': 'clojure',
                            'dart': 'dart',
                            'groovy': 'groovy', 'gradle': 'groovy',
                        }
                        lang = lang_map.get(ext, 'text')
                    md_lines.append("**vulnerability code:**")
                    md_lines.append("")
                    md_lines.append(f"```{lang}")
                    md_lines.append(f.code_snippet.strip())
                    md_lines.append("```")
                    md_lines.append("")

                if f.suggestion:
                    md_lines.append("**Repair suggestions:**")
                    md_lines.append("")
                    md_lines.append(f.suggestion)
                    md_lines.append("")

                if f.fix_code:
                    md_lines.append("**Reference repair code:**")
                    md_lines.append("")
                    md_lines.append(f"```{lang if f.file_path else 'text'}")
                    md_lines.append(f.fix_code.strip())
                    md_lines.append("```")
                    md_lines.append("")

                #  add PoC Details
                if f.has_poc:
                    md_lines.append("**Proof of concept (PoC):**")
                    md_lines.append("")

                    if f.poc_description:
                        md_lines.append(f"*{f.poc_description}*")
                        md_lines.append("")

                    if f.poc_steps:
                        md_lines.append("**Reproduction steps:**")
                        md_lines.append("")
                        for step_idx, step in enumerate(f.poc_steps, 1):
                            md_lines.append(f"{step_idx}. {step}")
                        md_lines.append("")

                    if f.poc_code:
                        md_lines.append("**PoC code:**")
                        md_lines.append("")
                        md_lines.append("```")
                        md_lines.append(f.poc_code.strip())
                        md_lines.append("```")
                        md_lines.append("")

                md_lines.append("---")
                md_lines.append("")

    # Remediation Priority
    if critical > 0 or high > 0:
        md_lines.append("## Fix priority recommendations")
        md_lines.append("")
        md_lines.append("Based on the discovered vulnerabilities, we recommend fixing them in the following priority:")
        md_lines.append("")
        priority_idx = 1
        if critical > 0:
            md_lines.append(f"{priority_idx}. **Fix now:** Process {critical} critical vulnerability - may cause serious impact")
            priority_idx += 1
        if high > 0:
            md_lines.append(f"{priority_idx}. **high priority:** in 1 Repair within a week {high} high risk vulnerability")
            priority_idx += 1
        if medium > 0:
            md_lines.append(f"{priority_idx}. **Explicitly convey context and findings:** in 2-4 Repair within a week {medium} medium-risk vulnerability")
            priority_idx += 1
        if low > 0:
            md_lines.append(f"{priority_idx}. **low priority:** Handled in routine maintenance {low} low-severity vulnerability")
            priority_idx += 1
        md_lines.append("")

    # Footer
    md_lines.append("---")
    md_lines.append("")
    md_lines.append("*This report is provided by BlueWhale - AI Driven safety analysis system generation*")
    md_lines.append("")
    content = "\n".join(md_lines)
    
    filename = f"audit_report_{task.id[:8]}_{datetime.now().strftime('%Y%m%d')}.md"
    
    from fastapi.responses import Response
    return Response(
        content=content,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )
