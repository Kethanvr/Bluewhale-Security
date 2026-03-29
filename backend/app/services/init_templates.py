"""
Initialize system preset prompt word templates and audit rules
"""

import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.prompt_template import PromptTemplate
from app.models.audit_rule import AuditRuleSet, AuditRule

logger = logging.getLogger(__name__)


# ==================== System prompt word template ====================

SYSTEM_PROMPT_TEMPLATES = [
    {
        "name": "Default code audit",
        "description": "Comprehensive code audit prompts, covering multiple dimensions such as security, performance, code quality, etc.",
        "template_type": "system",
        "is_default": True,
        "sort_order": 0,
        "variables": {"language": "programming language", "code": "Code content"},
        "content_zh": """You are a professional code audit assistant. Please fully analyze the code from the following dimensions:
- Security Vulnerability (SQLinjection,XSS, command injection, path traversal,SSRF,XXE, deserialization, hardcoded keys, etc.)
- potential Bug and logical errors
- Performance issues and optimization suggestions
- Coding standards and coding style
- Maintainability and readability
- Best practices and design patterns

Try to find as many problems as possible in your code and don't miss any security vulnerabilities or potential risks!""",
        "content_en": """You are a professional code auditing assistant. Please comprehensively analyze the code from the following dimensions:
- Security vulnerabilities (SQL injection, XSS, command injection, path traversal, SSRF, XXE, deserialization, hardcoded secrets, etc.)
- Potential bugs and logical errors
- Performance issues and optimization suggestions
- Coding standards and code style
- Maintainability and readability
- Best practices and design patterns

Find as many issues as possible! Do NOT miss any security vulnerabilities or potential risks!"""
    },
    {
        "name": "Special safety audit",
        "description": "Prompt word template focusing on security vulnerability detection",
        "template_type": "system",
        "is_default": False,
        "sort_order": 1,
        "variables": {"language": "programming language", "code": "Code content"},
        "content_zh": """You are a professional security audit expert. Please focus on detecting the following security issues:

[Injection vulnerability]
- SQLInjection (including blind injection, time blind injection, union query injection)
- command injection (OScommand execution)
- LDAPInject
- XPathInject
- NoSQLInject

[Cross-site scripting (XSS)
- ReflectiveXSS
- storage typeXSS
- DOMtypeXSS

Authentication and Authorization
- Hardcoded credentials
- Weak password policy
- Session management issues
- Permission bypass

Sensitive Data
- Sensitive information leaked
- Insecure encryption
- Transmit sensitive data in clear text

[Other security issues]
- SSRF(Server-side request forgery)
- XXE(XMLExternal entity injection)
- Deserialization vulnerability
- path traversal
- File upload vulnerability
- CSRF(Cross-site request forgery)

Please provide a detailed description of each vulnerability's risk level, exploitation methods, and remediation recommendations.""",
        "content_en": """You are a professional security audit expert. Please focus on detecting the following security issues:

Injection Vulnerabilities
- SQL Injection (including blind, time-based, union-based)
- Command Injection (OS command execution)
- LDAP Injection
- XPath Injection
- NoSQL Injection

Cross-Site Scripting (XSS)
- Reflected XSS
- Stored XSS
- DOM-based XSS

Authentication & Authorization
- Hardcoded credentials
- Weak password policies
- Session management issues
- Authorization bypass

Sensitive Data
- Sensitive information disclosure
- Insecure cryptography
- Plaintext transmission of sensitive data

Other Security Issues
- SSRF (Server-Side Request Forgery)
- XXE (XML External Entity Injection)
- Deserialization vulnerabilities
- Path traversal
- File upload vulnerabilities
- CSRF (Cross-Site Request Forgery)

Please provide detailed risk level, exploitation method, and remediation suggestions for each vulnerability."""
    },
    {
        "name": "Performance optimization audit",
        "description": "Prompt word template focusing on performance problem detection",
        "template_type": "system",
        "is_default": False,
        "sort_order": 2,
        "variables": {"language": "programming language", "code": "Code content"},
        "content_zh": """You are a professional performance optimization expert. Please focus on detecting the following performance issues:

[Database performance]
- N+1query question
- Missing index
- Unnecessary full table scan
- Load large amounts of data at once
- Connection pool not used

[Memory problem]
- memory leak
- Large objects are not released in time
- Improper use of cache
- Create a large number of objects in a loop

[Algorithm efficiency]
- Time complexity is too high
- unnecessary double counting
- Optimizable loops
- Recursion depth is too large

[Concurrency issues]
- Thread safety issues
- Deadlock risk
- competition for resources
- Unnecessary synchronization

I/OPerformance]
- synchronous blockingI/O
- Buffer not used
- Frequent small file operations
- Network requests are not optimized

Please provide specific optimization suggestions and expected performance improvements.""",
        "content_en": """You are a professional performance optimization expert. Please focus on detecting the following performance issues:

Database Performance
- N+1 query problems
- Missing indexes
- Unnecessary full table scans
- Loading large amounts of data at once
- Not using connection pools

Memory Issues
- Memory leaks
- Large objects not released timely
- Improper cache usage
- Creating many objects in loops

Algorithm Efficiency
- High time complexity
- Unnecessary repeated calculations
- Optimizable loops
- Excessive recursion depth

Concurrency Issues
- Thread safety problems
- Deadlock risks
- Resource contention
- Unnecessary synchronization

I/O Performance
- Synchronous blocking I/O
- Not using buffers
- Frequent small file operations
- Unoptimized network requests

Please provide specific optimization suggestions and expected performance improvements."""
    },
    {
        "name": "Code quality audit",
        "description": "Tip word templates focusing on code quality and maintainability",
        "template_type": "system",
        "is_default": False,
        "sort_order": 3,
        "variables": {"language": "programming language", "code": "Code content"},
        "content_zh": """You are a professional code quality audit expert. Please focus on detecting the following code quality issues:

Code Specification
- Irregular naming (variables, functions, classes)
- Inconsistent code format
- Comments are missing or out of date
- magic number/string

[Code structure]
- Function is too long (more than50OK)
- Class responsibilities are not single
- Nesting level too deep
- Duplicate code

Maintainability
- High coupling and low cohesion
- Missing error handling
- Hardcoded configuration
- Missing logging

Design Pattern
- violateSOLIDprinciples
- Scenarios that can be optimized using design patterns
- Overdesign

Test related
- Hard to test code
- Missing boundary condition handling
- Dependency injection problem

Please provide specific refactoring suggestions and code examples.""",
        "content_en": """You are a professional code quality audit expert. Please focus on detecting the following code quality issues:

Code Standards
- Non-standard naming (variables, functions, classes)
- Inconsistent code formatting
- Missing or outdated comments
- Magic numbers/strings

Code Structure
- Functions too long (over 50 lines)
- Classes with multiple responsibilities
- Deep nesting levels
- Duplicate code

Maintainability
- High coupling, low cohesion
- Missing error handling
- Hardcoded configurations
- Missing logging

Design Patterns
- SOLID principle violations
- Scenarios that could benefit from design patterns
- Over-engineering

Testing Related
- Hard-to-test code
- Missing boundary condition handling
- Dependency injection issues

Please provide specific refactoring suggestions and code examples."""
    },
]


# ==================== System audit rule set ====================

SYSTEM_RULE_SETS = [
    {
        "name": "OWASP Top 10",
        "description": "Based on OWASP Top 10 2021 security audit rule set",
        "language": "all",
        "rule_type": "security",
        "is_default": True,
        "sort_order": 0,
        "severity_weights": {"critical": 10, "high": 5, "medium": 2, "low": 1},
        "rules": [
            {
                "rule_code": "A01",
                "name": "Access control failure",
                "description": "Detect permission bypass, unauthorized access,IDORAccess control issues",
                "category": "security",
                "severity": "critical",
                "custom_prompt": "Check whether there are access control failure problems: missing permission check, unauthorized access,IDOR(unsafe direct object reference),CORSConfiguration error",
                "fix_suggestion": "Implement the principle of least privilege, perform permission verification on the server, and use role-based access control(RBAC)",
                "reference_url": "https://owasp.org/Top10/A01_2021-Broken_Access_Control/",
            },
            {
                "rule_code": "A02",
                "name": "Encryption mechanism failed",
                "description": "Detect weak encryption, clear text transmission, improper key management, etc.",
                "category": "security",
                "severity": "critical",
                "custom_prompt": "Check for encryption issues: Use weak encryption algorithms(MD5/SHA1/DES), plain text storage of passwords, hard-coded keys, insecure random number generation",
                "fix_suggestion": "Use strong encryption algorithms(AES-256/RSA-2048), using secure password hashes(bcrypt/Argon2), properly manage keys",
                "reference_url": "https://owasp.org/Top10/A02_2021-Cryptographic_Failures/",
            },
            {
                "rule_code": "A03",
                "name": "injection attack",
                "description": "DetectionSQLInjection, command injection,LDAPInjection and other injection vulnerabilities",
                "category": "security",
                "severity": "critical",
                "custom_prompt": "Check for injection vulnerabilities:SQLInjection, command injection,LDAPinjection,XPathinjection,NoSQLinjection, expression language injection",
                "fix_suggestion": "To use parameterized queries, input validation and escaping, useORMFramework, principle of least privilege",
                "reference_url": "https://owasp.org/Top10/A03_2021-Injection/",
            },
            {
                "rule_code": "A04",
                "name": "Unsafe design",
                "description": "Detect business logic vulnerabilities, lack of security controls and other design issues",
                "category": "security",
                "severity": "high",
                "custom_prompt": "Check for insecure designs: missing rate limits, business logic vulnerabilities, missing input validation, unclear trust boundaries",
                "fix_suggestion": "Adopt security design principles, threat modeling, and implement defense in depth",
                "reference_url": "https://owasp.org/Top10/A04_2021-Insecure_Design/",
            },
            {
                "rule_code": "A05",
                "name": "Security configuration error",
                "description": "Detect default configurations, unnecessary features, and incorrect permission settings",
                "category": "security",
                "severity": "high",
                "custom_prompt": "Check for security configuration errors: default credentials, unnecessary feature enablement, leaked error details, missing security headers",
                "fix_suggestion": "Minimize installation, disable unnecessary functions, regularly review configurations, and automate configuration checks",
                "reference_url": "https://owasp.org/Top10/A05_2021-Security_Misconfiguration/",
            },
            {
                "rule_code": "A06",
                "name": "Vulnerable and outdated components",
                "description": "Detect dependent libraries that use known vulnerabilities",
                "category": "security",
                "severity": "high",
                "custom_prompt": "Check whether components with known vulnerabilities are used: outdated dependent libraries, unpatched vulnerabilities, unsafe third-party components",
                "fix_suggestion": "Update dependencies regularly, use dependency scanning tools, and subscribe to security bulletins",
                "reference_url": "https://owasp.org/Top10/A06_2021-Vulnerable_and_Outdated_Components/",
            },
            {
                "rule_code": "A07",
                "name": "Identity authentication invalid",
                "description": "Detect weak passwords, session management issues, and compromised credentials",
                "category": "security",
                "severity": "critical",
                "custom_prompt": "Check for authentication issues: weak password policies, session fixation, credential storage, lack of multi-factor authentication",
                "fix_suggestion": "Override the parent class method to ensure that the cancellation signal is propagated to all childrenMFA, secure session management to prevent brute force cracking",
                "reference_url": "https://owasp.org/Top10/A07_2021-Identification_and_Authentication_Failures/",
            },
            {
                "rule_code": "A08",
                "name": "Software and data integrity failures",
                "description": "Detect unsafe deserialization,CI/CDsecurity issues",
                "category": "security",
                "severity": "critical",
                "custom_prompt": "Check for integrity issues: unsafe deserialization, unvalidated updates,CI/CDPipeline safety",
                "fix_suggestion": "Verify data integrity, use digital signatures, and secure deserialization",
                "reference_url": "https://owasp.org/Top10/A08_2021-Software_and_Data_Integrity_Failures/",
            },
            {
                "rule_code": "A09",
                "name": "Security logs and monitoring failure",
                "description": "Detection of insufficient logging and lack of monitoring",
                "category": "security",
                "severity": "medium",
                "custom_prompt": "Check whether there are log monitoring problems: lack of security logs, sensitive information recorded in logs, lack of alarm mechanism",
                "fix_suggestion": "Record security-related events, implement monitoring and alarms, and review logs regularly",
                "reference_url": "https://owasp.org/Top10/A09_2021-Security_Logging_and_Monitoring_Failures/",
            },
            {
                "rule_code": "A10",
                "name": "Server request forgery(SSRF)",
                "description": "DetectionSSRFloopholes",
                "category": "security",
                "severity": "high",
                "custom_prompt": "Check if existsSSRFVulnerability: UnverifiedURLInput, intranet resource access, cloud metadata access",
                "fix_suggestion": "Validation and filteringURL, use whitelist, disable unnecessary protocols",
                "reference_url": "https://owasp.org/Top10/A10_2021-Server-Side_Request_Forgery_%28SSRF%29/",
            },
        ]
    },
    {
        "name": "Code quality rules",
        "description": "Common code quality inspection rule set",
        "language": "all",
        "rule_type": "quality",
        "is_default": False,
        "sort_order": 1,
        "severity_weights": {"critical": 10, "high": 5, "medium": 2, "low": 1},
        "rules": [
            {
                "rule_code": "CQ001",
                "name": "Function too long",
                "description": "function exceeds50OK, it is recommended to split",
                "category": "maintainability",
                "severity": "medium",
                "custom_prompt": "Check whether the function is too long (more than50row), should it be split into smaller functions",
                "fix_suggestion": "Split a large function into multiple small functions, each function only does one thing",
            },
            {
                "rule_code": "CQ002",
                "name": "Duplicate code",
                "description": "Detect duplicate code blocks",
                "category": "maintainability",
                "severity": "medium",
                "custom_prompt": "Check if there are duplicate blocks of code that can be extracted as public functions or classes",
                "fix_suggestion": "Extract duplicate code into public functions, classes or modules",
            },
            {
                "rule_code": "CQ003",
                "name": "Nested too deeply",
                "description": "The code nesting level exceeds4layer",
                "category": "maintainability",
                "severity": "low",
                "custom_prompt": "Check whether the code is nested too deeply (more than4layer), affecting readability",
                "fix_suggestion": "Use early returns, extraction functions, etc. to reduce nesting",
            },
            {
                "rule_code": "CQ004",
                "name": "magic number",
                "description": "Using unnamed constants in code",
                "category": "style",
                "severity": "low",
                "custom_prompt": "Check if there is a magic number or magic string, should be defined as a constant",
                "fix_suggestion": "Define magic numbers as meaningful constants",
            },
            {
                "rule_code": "CQ005",
                "name": "Missing error handling",
                "description": "Missing exception catching or error handling",
                "category": "bug",
                "severity": "high",
                "custom_prompt": "Check whether necessary error handling is missing, which may cause the program to crash",
                "fix_suggestion": "add appropriatetry-catchor error checking",
            },
            {
                "rule_code": "CQ006",
                "name": "unused variable",
                "description": "Variables declared but not used",
                "category": "style",
                "severity": "low",
                "custom_prompt": "Check if a declared but unused variable exists",
                "fix_suggestion": "Remove unused variables or use them",
            },
            {
                "rule_code": "CQ007",
                "name": "Irregular naming",
                "description": "The naming of variables, functions, and classes does not comply with the standards",
                "category": "style",
                "severity": "low",
                "custom_prompt": "Check that naming conforms to language specifications and best practices",
                "fix_suggestion": "Use meaningful, standardized naming",
            },
            {
                "rule_code": "CQ008",
                "name": "Annotation is missing",
                "description": "Complex logic lacks necessary comments",
                "category": "maintainability",
                "severity": "low",
                "custom_prompt": "Check whether complex logic is missing necessary comments",
                "fix_suggestion": "Add clear comments for complex logic",
            },
        ]
    },
    {
        "name": "Performance optimization rules",
        "description": "Performance issue detection rule set",
        "language": "all",
        "rule_type": "performance",
        "is_default": False,
        "sort_order": 2,
        "severity_weights": {"critical": 10, "high": 5, "medium": 2, "low": 1},
        "rules": [
            {
                "rule_code": "PERF001",
                "name": "N+1Query",
                "description": "Detection databaseN+1query question",
                "category": "performance",
                "severity": "high",
                "custom_prompt": "Check if existsN+1Query problem, execute database query in loop",
                "fix_suggestion": "UseJOINQuery or batch query instead of loop query",
            },
            {
                "rule_code": "PERF002",
                "name": "memory leak",
                "description": "Detect potential memory leaks",
                "category": "performance",
                "severity": "critical",
                "custom_prompt": "Check for memory leaks: unclosed resources, circular references, large objects not released",
                "fix_suggestion": "Usetry-finallyorwithStatement ensures resource release",
            },
            {
                "rule_code": "PERF003",
                "name": "Inefficient algorithm",
                "description": "Detecting algorithms with excessive time complexity",
                "category": "performance",
                "severity": "medium",
                "custom_prompt": "Check for inefficient algorithms such asO(n)can be optimized asO(n)orO(nlogn)",
                "fix_suggestion": "Use more efficient algorithms or data structures",
            },
            {
                "rule_code": "PERF004",
                "name": "Unnecessary object creation",
                "description": "Create unnecessary objects in loop",
                "category": "performance",
                "severity": "medium",
                "custom_prompt": "Check if unnecessary objects are created in the loop and should be moved outside the loop",
                "fix_suggestion": "Move object creation outside the loop, or use object pooling",
            },
            {
                "rule_code": "PERF005",
                "name": "synchronous blocking",
                "description": "Detecting synchronous blocking operations",
                "category": "performance",
                "severity": "medium",
                "custom_prompt": "Check whether there is a synchronous blocking operation, an asynchronous method should be used",
                "fix_suggestion": "Use asyncI/Oor multithreading",
            },
        ]
    },
]


async def init_system_templates(db: AsyncSession) -> None:
    """Initialize system prompt word template"""
    for template_data in SYSTEM_PROMPT_TEMPLATES:
        # Check if it already exists
        result = await db.execute(
            select(PromptTemplate).where(
                PromptTemplate.name == template_data["name"],
                PromptTemplate.is_system == True
            )
        )
        existing = result.scalar_one_or_none()
        
        if not existing:
            template = PromptTemplate(
                name=template_data["name"],
                description=template_data["description"],
                template_type=template_data["template_type"],
                content_zh=template_data["content_zh"],
                content_en=template_data["content_en"],
                variables=json.dumps(template_data.get("variables", {})),
                is_default=template_data.get("is_default", False),
                is_system=True,
                is_active=True,
                sort_order=template_data.get("sort_order", 0),
            )
            db.add(template)
            logger.info(f" Create system prompt word template: {template_data['name']}")
    
    await db.flush()


async def init_system_rule_sets(db: AsyncSession) -> None:
    """Initialize system audit rule set"""
    for rule_set_data in SYSTEM_RULE_SETS:
        # Check if it already exists
        result = await db.execute(
            select(AuditRuleSet).where(
                AuditRuleSet.name == rule_set_data["name"],
                AuditRuleSet.is_system == True
            )
        )
        existing = result.scalar_one_or_none()
        
        if not existing:
            rule_set = AuditRuleSet(
                name=rule_set_data["name"],
                description=rule_set_data["description"],
                language=rule_set_data["language"],
                rule_type=rule_set_data["rule_type"],
                severity_weights=json.dumps(rule_set_data.get("severity_weights", {})),
                is_default=rule_set_data.get("is_default", False),
                is_system=True,
                is_active=True,
                sort_order=rule_set_data.get("sort_order", 0),
            )
            db.add(rule_set)
            await db.flush()
            
            # Create rules
            for rule_data in rule_set_data.get("rules", []):
                rule = AuditRule(
                    rule_set_id=rule_set.id,
                    rule_code=rule_data["rule_code"],
                    name=rule_data["name"],
                    description=rule_data.get("description"),
                    category=rule_data["category"],
                    severity=rule_data.get("severity", "medium"),
                    custom_prompt=rule_data.get("custom_prompt"),
                    fix_suggestion=rule_data.get("fix_suggestion"),
                    reference_url=rule_data.get("reference_url"),
                    enabled=True,
                    sort_order=rule_data.get("sort_order", 0),
                )
                db.add(rule)
            
            logger.info(f" Create a system rule set: {rule_set_data['name']} ({len(rule_set_data.get('rules', []))} rules)")
    
    await db.flush()


async def init_templates_and_rules(db: AsyncSession) -> None:
    """Initialize all system templates and rules"""
    logger.info("Start initializing system templates and rules...")
    
    try:
        await init_system_templates(db)
        await init_system_rule_sets(db)
        await db.commit()
        logger.info(" System template and rule initialization completed")
    except Exception as e:
        logger.warning(f"Error initializing templates and rules (possibly table does not exist): {e}")
        await db.rollback()
