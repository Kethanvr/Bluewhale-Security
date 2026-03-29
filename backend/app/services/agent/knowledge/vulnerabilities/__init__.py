"""
Vulnerability type knowledge module

Contains expertise across various vulnerability types
"""

from .injection import SQL_INJECTION, NOSQL_INJECTION, COMMAND_INJECTION, CODE_INJECTION
from .xss import XSS_REFLECTED, XSS_STORED, XSS_DOM
from .auth import AUTH_BYPASS, IDOR, BROKEN_ACCESS_CONTROL
from .crypto import WEAK_CRYPTO, HARDCODED_SECRETS
from .ssrf import SSRF
from .deserialization import INSECURE_DESERIALIZATION
from .path_traversal import PATH_TRAVERSAL
from .xxe import XXE
from .race_condition import RACE_CONDITION
from .csrf import CSRF
from .business_logic import BUSINESS_LOGIC, RATE_LIMITING
from .open_redirect import OPEN_REDIRECT

# All vulnerability knowledge documents
ALL_VULNERABILITY_DOCS = [
    # Injection class
    SQL_INJECTION,
    NOSQL_INJECTION,
    COMMAND_INJECTION,
    CODE_INJECTION,
    # XSSclass
    XSS_REFLECTED,
    XSS_STORED,
    XSS_DOM,
    # Authentication and authorization
    AUTH_BYPASS,
    IDOR,
    BROKEN_ACCESS_CONTROL,
    # Encryption class
    WEAK_CRYPTO,
    HARDCODED_SECRETS,
    # Request forgery
    CSRF,
    SSRF,
    # Others
    INSECURE_DESERIALIZATION,
    PATH_TRAVERSAL,
    XXE,
    RACE_CONDITION,
    BUSINESS_LOGIC,
    RATE_LIMITING,
    OPEN_REDIRECT,
]

__all__ = [
    "ALL_VULNERABILITY_DOCS",
    # Injection class
    "SQL_INJECTION",
    "NOSQL_INJECTION", 
    "COMMAND_INJECTION",
    "CODE_INJECTION",
    # XSSclass
    "XSS_REFLECTED",
    "XSS_STORED",
    "XSS_DOM",
    # Authentication and authorization
    "AUTH_BYPASS",
    "IDOR",
    "BROKEN_ACCESS_CONTROL",
    # Encryption class
    "WEAK_CRYPTO",
    "HARDCODED_SECRETS",
    # Request forgery
    "CSRF",
    "SSRF",
    # Others
    "INSECURE_DESERIALIZATION",
    "PATH_TRAVERSAL",
    "XXE",
    "RACE_CONDITION",
    "BUSINESS_LOGIC",
    "RATE_LIMITING",
    "OPEN_REDIRECT",
]

