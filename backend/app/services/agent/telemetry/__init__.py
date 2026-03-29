"""
telemetry module

Provide complete audit trail and data persistence functions
"""

from .tracer import Tracer, get_global_tracer, set_global_tracer

__all__ = [
    "Tracer",
    "get_global_tracer",
    "set_global_tracer",
]
