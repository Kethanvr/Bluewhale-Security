"""
Agent State persistence module

provide Agent State persistence and recovery functions:
- Agent State serialization and deserialization
- Checkpoint save and restore
- Message history persistence
- Perform record persistence
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from pathlib import Path

from .state import AgentState, AgentStatus
from .registry import agent_registry

logger = logging.getLogger(__name__)


class AgentStatePersistence:
    """
    Agent State persistence manager
    
    Support:
    - File system persistence
    - Database persistence (optional)
    - Checkpoint mechanism
    """
    
    def __init__(
        self,
        persist_dir: str = "./agent_checkpoints",
        use_database: bool = False,
        db_session_factory=None,
    ):
        """
        Initialize the persistence manager
        
        Args:
            persist_dir: persistence directory
            use_database: Whether to use database persistence
            db_session_factory: Database session factory
        """
        self.persist_dir = Path(persist_dir)
        self.use_database = use_database
        self.db_session_factory = db_session_factory
        
        # Make sure the directory exists
        self.persist_dir.mkdir(parents=True, exist_ok=True)
    
    # ============ File system persistence ============
    
    def save_state(self, state: AgentState, checkpoint_name: Optional[str] = None) -> str:
        """
        save Agent status to file
        
        Args:
            state: Agent Status
            checkpoint_name: Checkpoint name (optional)
            
        Returns:
            Saved file path
        """
        # Generate file name
        if checkpoint_name:
            filename = f"{state.agent_id}_{checkpoint_name}.json"
        else:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filename = f"{state.agent_id}_{timestamp}.json"
        
        filepath = self.persist_dir / filename
        
        # serialization status
        state_dict = self._serialize_state(state)
        
        # save to file
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(state_dict, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved agent state to {filepath}")
        return str(filepath)
    
    def load_state(self, filepath: str) -> Optional[AgentState]:
        """
        Load from file Agent Status
        
        Args:
            filepath: file path
            
        Returns:
            Agent Status, returned if loading fails None
        """
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                state_dict = json.load(f)
            
            state = self._deserialize_state(state_dict)
            logger.info(f"Loaded agent state from {filepath}")
            return state
            
        except Exception as e:
            logger.error(f"Failed to load agent state from {filepath}: {e}")
            return None
    
    def load_latest_checkpoint(self, agent_id: str) -> Optional[AgentState]:
        """
        load specified Agent latest checkpoint
        
        Args:
            agent_id: Agent ID
            
        Returns:
            Agent Status
        """
        # Find all matching checkpoint files
        pattern = f"{agent_id}_*.json"
        checkpoints = list(self.persist_dir.glob(pattern))
        
        if not checkpoints:
            logger.warning(f"No checkpoints found for agent {agent_id}")
            return None
        
        # Sort by modification time, take the latest
        latest = max(checkpoints, key=lambda p: p.stat().st_mtime)
        return self.load_state(str(latest))
    
    def list_checkpoints(self, agent_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List checkpoints
        
        Args:
            agent_id: Agent ID(optional, list all if not specified)
            
        Returns:
            Checkpoint information list
        """
        if agent_id:
            pattern = f"{agent_id}_*.json"
        else:
            pattern = "*.json"
        
        checkpoints = []
        for filepath in self.persist_dir.glob(pattern):
            stat = filepath.stat()
            checkpoints.append({
                "filepath": str(filepath),
                "filename": filepath.name,
                "size_bytes": stat.st_size,
                "created_at": datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc).isoformat(),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            })
        
        # Sort by modification time
        checkpoints.sort(key=lambda x: x["modified_at"], reverse=True)
        return checkpoints
    
    def delete_checkpoint(self, filepath: str) -> bool:
        """
        Delete checkpoint
        
        Args:
            filepath: file path
            
        Returns:
            Is deletion successful?
        """
        try:
            os.remove(filepath)
            logger.info(f"Deleted checkpoint: {filepath}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete checkpoint {filepath}: {e}")
            return False
    
    def cleanup_old_checkpoints(
        self,
        agent_id: str,
        keep_count: int = 5,
    ) -> int:
        """
        Clean old checkpoints and keep only the latest ones
        
        Args:
            agent_id: Agent ID
            keep_count: Number of checkpoints to keep
            
        Returns:
            Number of checkpoints deleted
        """
        checkpoints = self.list_checkpoints(agent_id)
        
        if len(checkpoints) <= keep_count:
            return 0
        
        # Delete old checkpoints
        to_delete = checkpoints[keep_count:]
        deleted = 0
        
        for cp in to_delete:
            if self.delete_checkpoint(cp["filepath"]):
                deleted += 1
        
        return deleted
    
    # ============ serialization/Deserialization ============
    
    def _serialize_state(self, state: AgentState) -> Dict[str, Any]:
        """serialization Agent Status"""
        return {
            "version": "1.0",
            "serialized_at": datetime.now(timezone.utc).isoformat(),
            "state": state.model_dump(),
        }
    
    def _deserialize_state(self, data: Dict[str, Any]) -> AgentState:
        """Deserialization Agent Status"""
        version = data.get("version", "1.0")
        state_data = data.get("state", data)
        
        # Handle version compatibility
        if version == "1.0":
            return AgentState(**state_data)
        else:
            logger.warning(f"Unknown state version: {version}, attempting to load anyway")
            return AgentState(**state_data)
    
    # ============ Database persistence ============
    
    async def save_state_to_db(
        self,
        state: AgentState,
        task_id: str,
    ) -> bool:
        """
        save Agent status to database
        
        Args:
            state: Agent Status
            task_id: associated tasks ID
            
        Returns:
            Is the save successful?
        """
        if not self.use_database or not self.db_session_factory:
            logger.warning("Database persistence not configured")
            return False
        
        try:
            async with self.db_session_factory() as session:
                from app.models.agent_task import AgentCheckpoint
                
                checkpoint = AgentCheckpoint(
                    task_id=task_id,
                    agent_id=state.agent_id,
                    agent_name=state.agent_name,
                    agent_type=state.agent_type,
                    state_data=state.model_dump_json(),
                    iteration=state.iteration,
                    status=state.status,
                    created_at=datetime.now(timezone.utc),
                )
                
                session.add(checkpoint)
                await session.commit()
                
                logger.debug(f"Saved agent state to database: {state.agent_id}")
                return True
                
        except Exception as e:
            logger.error(f"Failed to save agent state to database: {e}")
            return False
    
    async def load_state_from_db(
        self,
        task_id: str,
        agent_id: Optional[str] = None,
    ) -> Optional[AgentState]:
        """
        Load from database Agent Status
        
        Args:
            task_id: Task ID
            agent_id: Agent ID(optional)
            
        Returns:
            Agent Status
        """
        if not self.use_database or not self.db_session_factory:
            logger.warning("Database persistence not configured")
            return None
        
        try:
            async with self.db_session_factory() as session:
                from sqlalchemy import select
                from app.models.agent_task import AgentCheckpoint
                
                query = select(AgentCheckpoint).where(
                    AgentCheckpoint.task_id == task_id
                )
                
                if agent_id:
                    query = query.where(AgentCheckpoint.agent_id == agent_id)
                
                query = query.order_by(AgentCheckpoint.created_at.desc()).limit(1)
                
                result = await session.execute(query)
                checkpoint = result.scalar_one_or_none()
                
                if checkpoint:
                    state_data = json.loads(checkpoint.state_data)
                    return AgentState(**state_data)
                
                return None
                
        except Exception as e:
            logger.error(f"Failed to load agent state from database: {e}")
            return None


class CheckpointManager:
    """
    Checkpoint Manager
    
    Provides automatic checkpoint functionality:
    - Save checkpoints regularly
    - error recovery
    - State rollback
    """
    
    def __init__(
        self,
        persistence: AgentStatePersistence,
        auto_checkpoint_interval: int = 5,  # every N Iterations are automatically saved
    ):
        self.persistence = persistence
        self.auto_checkpoint_interval = auto_checkpoint_interval
        
        self._last_checkpoint_iteration: Dict[str, int] = {}
    
    def should_checkpoint(self, state: AgentState) -> bool:
        """
        Determine whether a checkpoint should be created
        
        Args:
            state: Agent Status
            
        Returns:
            Whether checkpoints should be created
        """
        last_iteration = self._last_checkpoint_iteration.get(state.agent_id, 0)
        return state.iteration - last_iteration >= self.auto_checkpoint_interval
    
    def create_checkpoint(
        self,
        state: AgentState,
        checkpoint_name: Optional[str] = None,
    ) -> str:
        """
        Create checkpoint
        
        Args:
            state: Agent Status
            checkpoint_name: Checkpoint name
            
        Returns:
            Checkpoint file path
        """
        filepath = self.persistence.save_state(state, checkpoint_name)
        self._last_checkpoint_iteration[state.agent_id] = state.iteration
        return filepath
    
    def auto_checkpoint(self, state: AgentState) -> Optional[str]:
        """
        Automatic checkpoints (if needed)
        
        Args:
            state: Agent Status
            
        Returns:
            Checkpoint file path, returned if not created None
        """
        if self.should_checkpoint(state):
            return self.create_checkpoint(state)
        return None
    
    def restore_from_checkpoint(
        self,
        agent_id: str,
        checkpoint_filepath: Optional[str] = None,
    ) -> Optional[AgentState]:
        """
        Restore from checkpoint
        
        Args:
            agent_id: Agent ID
            checkpoint_filepath: Checkpoint file path (optional, if not specified, the latest one will be used)
            
        Returns:
            restored Agent Status
        """
        if checkpoint_filepath:
            return self.persistence.load_state(checkpoint_filepath)
        else:
            return self.persistence.load_latest_checkpoint(agent_id)


# Global persistence manager
agent_persistence = AgentStatePersistence()
checkpoint_manager = CheckpointManager(agent_persistence)
