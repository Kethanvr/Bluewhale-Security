"""
Audit rule model - Store custom audit specifications
"""

import uuid
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Boolean, Integer, Float
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.db.base import Base


class AuditRuleSet(Base):
    """Audit ruleset table"""
    __tablename__ = "audit_rule_sets"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(100), nullable=False)  # Rule set name
    description = Column(Text, nullable=True)  # Rule set description
    
    # Applicable languages: all, python, javascript, java, go, etc.
    language = Column(String(50), default="all")
    
    # Rule set type: security(Safety), quality(quality), performance(performance), custom(Customize)
    rule_type = Column(String(50), default="custom")
    
    # Severity weight configuration (JSONFormat)
    # {"critical": 10, "high": 5, "medium": 2, "low": 1}
    severity_weights = Column(Text, default='{"critical": 10, "high": 5, "medium": 2, "low": 1}')
    
    # status flag
    is_default = Column(Boolean, default=False)  # Whether to set the default ruleset
    is_system = Column(Boolean, default=False)  # Whether the system has built-in
    is_active = Column(Boolean, default=True)  # Whether to enable
    
    # Sorting weight
    sort_order = Column(Integer, default=0)
    
    # Creator
    created_by = Column(String, ForeignKey("users.id"), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    rules = relationship("AuditRule", back_populates="rule_set", cascade="all, delete-orphan")


class AuditRule(Base):
    """Audit rules table"""
    __tablename__ = "audit_rules"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    rule_set_id = Column(String, ForeignKey("audit_rule_sets.id"), nullable=False)
    
    # Rule ID (unique identifier, such as SEC001, PERF002
    rule_code = Column(String(50), nullable=False)
    
    # Rule name
    name = Column(String(200), nullable=False)
    
    # Rule description
    description = Column(Text, nullable=True)
    
    # Rule Category: security, bug, performance, style, maintainability
    category = Column(String(50), nullable=False)
    
    # Default severity: critical, high, medium, low
    severity = Column(String(20), default="medium")
    
    # Custom detection prompt words (optional, used to enhanceLLMdetection)
    custom_prompt = Column(Text, nullable=True)
    
    # Repair suggestion template
    fix_suggestion = Column(Text, nullable=True)
    
    # Reference links (e.g.CWEOWASPLink)
    reference_url = Column(String(500), nullable=True)
    
    # Whether to enable
    enabled = Column(Boolean, default=True)
    
    # Sorting weight
    sort_order = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    rule_set = relationship("AuditRuleSet", back_populates="rules")
