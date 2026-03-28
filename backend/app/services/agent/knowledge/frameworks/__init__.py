"""
Framework security knowledge module

Contains security features and common vulnerability patterns of various frameworks
"""

from .fastapi import FASTAPI_SECURITY
from .django import DJANGO_SECURITY
from .flask import FLASK_SECURITY
from .express import EXPRESS_SECURITY
from .react import REACT_SECURITY
from .supabase import SUPABASE_SECURITY

# All framework knowledge documents
ALL_FRAMEWORK_DOCS = [
    FASTAPI_SECURITY,
    DJANGO_SECURITY,
    FLASK_SECURITY,
    EXPRESS_SECURITY,
    REACT_SECURITY,
    SUPABASE_SECURITY,
]

__all__ = [
    "ALL_FRAMEWORK_DOCS",
    "FASTAPI_SECURITY",
    "DJANGO_SECURITY",
    "FLASK_SECURITY",
    "EXPRESS_SECURITY",
    "REACT_SECURITY",
    "SUPABASE_SECURITY",
]
