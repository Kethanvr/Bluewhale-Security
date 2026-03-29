"""
prompt word template Schema
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from datetime import datetime


class PromptTemplateBase(BaseModel):
    """Prompt word template basicsSchema"""
    name: str = Field(..., min_length=1, max_length=100, description="Template name")
    description: Optional[str] = Field(None, description="Template description")
    template_type: str = Field("system", description="template type: system/user/analysis")
    content_zh: Optional[str] = Field(None, description="Chinese prompt words")
    content_en: Optional[str] = Field(None, description="English prompt words")
    variables: Optional[Dict[str, str]] = Field(default_factory=dict, description="Template variable description")
    is_active: bool = Field(True, description="Whether to enable")
    sort_order: int = Field(0, description="Sorting weight")


class PromptTemplateCreate(PromptTemplateBase):
    """Create prompt word template"""
    pass


class PromptTemplateUpdate(BaseModel):
    """Update prompt word template"""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    template_type: Optional[str] = None
    content_zh: Optional[str] = None
    content_en: Optional[str] = None
    variables: Optional[Dict[str, str]] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


class PromptTemplateResponse(PromptTemplateBase):
    """prompt word template response"""
    id: str
    is_default: bool = False
    is_system: bool = False
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PromptTemplateListResponse(BaseModel):
    """Prompt word template list response"""
    items: List[PromptTemplateResponse]
    total: int


class PromptTestRequest(BaseModel):
    """prompt word test request"""
    content: str = Field(..., description="Prompt word content")
    language: str = Field("python", description="programming language")
    code: str = Field(..., description="test code")
    output_language: str = Field("zh", description="Output language: zh/en")


class PromptTestResponse(BaseModel):
    """prompt word test response"""
    success: bool
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time: Optional[float] = None
