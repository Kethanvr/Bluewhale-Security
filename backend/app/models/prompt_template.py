"""
Prompt word template model - Store custom audit prompt words
"""

import uuid
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Boolean, Integer
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.db.base import Base


class PromptTemplate(Base):
    """Prompt word template table"""
    __tablename__ = "prompt_templates"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False)  # Template name
    description = Column(Text, nullable=True)  # Template description
    
    # template type: system(System prompt word), user(User prompt words), analysis(Analyze prompt words)
    template_type = Column(String(50), default="system")
    
    # Prompt word content (supports Chinese and English)
    content_zh = Column(Text, nullable=True)  # Chinese prompt words
    content_en = Column(Text, nullable=True)  # English prompt words
    
    # Template variable description (JSONFormat)
    variables = Column(Text, default="{}")  # {"language": "programming language", "code": "Code content"}
    
    # status flag
    is_default = Column(Boolean, default=False)  # Whether to use the default template
    is_system = Column(Boolean, default=False)  # Whether it is built-in in the system (cannot be deleted)
    is_active = Column(Boolean, default=True)  # Whether to enable
    
    # Sorting weight
    sort_order = Column(Integer, default=0)
    
    # Creator (system template is empty)
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
