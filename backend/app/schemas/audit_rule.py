"""
Audit rules Schema
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime


# ==================== Audit rules ====================

class AuditRuleBase(BaseModel):
    """Audit Rules BasicsSchema"""
    rule_code: str = Field(..., min_length=1, max_length=50, description="Rule ID")
    name: str = Field(..., min_length=1, max_length=200, description="Rule name")
    description: Optional[str] = Field(None, description="Rule description")
    category: str = Field(..., description="Rule Category: security/bug/performance/style/maintainability")
    severity: str = Field("medium", description="Severity: critical/high/medium/low")
    custom_prompt: Optional[str] = Field(None, description="Custom detection prompt words")
    fix_suggestion: Optional[str] = Field(None, description="Repair suggestion template")
    reference_url: Optional[str] = Field(None, max_length=500, description="Reference link")
    enabled: bool = Field(True, description="Whether to enable")
    sort_order: int = Field(0, description="Sorting weight")


class AuditRuleCreate(AuditRuleBase):
    """Create audit rules"""
    pass


class AuditRuleUpdate(BaseModel):
    """Update audit rules"""
    rule_code: Optional[str] = Field(None, min_length=1, max_length=50)
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    category: Optional[str] = None
    severity: Optional[str] = None
    custom_prompt: Optional[str] = None
    fix_suggestion: Optional[str] = None
    reference_url: Optional[str] = None
    enabled: Optional[bool] = None
    sort_order: Optional[int] = None


class AuditRuleResponse(AuditRuleBase):
    """Audit rule response"""
    id: str
    rule_set_id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ==================== Audit rule set ====================

class AuditRuleSetBase(BaseModel):
    """Audit rule set basicsSchema"""
    name: str = Field(..., min_length=1, max_length=100, description="Rule set name")
    description: Optional[str] = Field(None, description="Rule set description")
    language: str = Field("all", description="Applicable languages")
    rule_type: str = Field("custom", description="Rule set type: security/quality/performance/custom")
    severity_weights: Optional[Dict[str, int]] = Field(
        default_factory=lambda: {"critical": 10, "high": 5, "medium": 2, "low": 1},
        description="Severity weight"
    )
    is_active: bool = Field(True, description="Whether to enable")
    sort_order: int = Field(0, description="Sorting weight")


class AuditRuleSetCreate(AuditRuleSetBase):
    """Create an audit rule set"""
    rules: Optional[List[AuditRuleCreate]] = Field(default_factory=list, description="Rule list")


class AuditRuleSetUpdate(BaseModel):
    """Update audit ruleset"""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    language: Optional[str] = None
    rule_type: Optional[str] = None
    severity_weights: Optional[Dict[str, int]] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class AuditRuleSetResponse(AuditRuleSetBase):
    """Audit ruleset response"""
    id: str
    is_default: bool = False
    is_system: bool = False
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    rules: List[AuditRuleResponse] = Field(default_factory=list)
    rules_count: int = 0
    enabled_rules_count: int = 0

    class Config:
        from_attributes = True


class AuditRuleSetListResponse(BaseModel):
    """Audit ruleset list response"""
    items: List[AuditRuleSetResponse]
    total: int


class AuditRuleSetExport(BaseModel):
    """Rule set export format"""
    name: str
    description: Optional[str]
    language: str
    rule_type: str
    severity_weights: Dict[str, int]
    rules: List[AuditRuleBase]
    export_version: str = "1.0"


class AuditRuleSetImport(BaseModel):
    """Rule set import format"""
    name: str
    description: Optional[str] = None
    language: str = "all"
    rule_type: str = "custom"
    severity_weights: Optional[Dict[str, int]] = None
    rules: List[AuditRuleCreate]
