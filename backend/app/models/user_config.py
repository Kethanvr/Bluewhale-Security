"""
User configuration model - Store user'sLLMand other configurations
"""

import uuid
from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.db.base import Base


class UserConfig(Base):
    """User configuration table"""
    __tablename__ = "user_configs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False, unique=True)
    
    # LLMconfigure(JSONformat storage)
    llm_config = Column(Text, default="{}")
    
    # Other configurations (JSONformat storage)
    other_config = Column(Text, default="{}")
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    user = relationship("User", backref="config")






