"""
Database initialization module
Create a default demo account and demo data on app launch
"""
import json
import logging
from datetime import datetime, timedelta, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.security import get_password_hash
from app.models.user import User
from app.models.project import Project, ProjectMember
from app.models.audit import AuditTask, AuditIssue
from app.models.analysis import InstantAnalysis

logger = logging.getLogger(__name__)

# Default demo account configuration
DEFAULT_DEMO_EMAIL = "demo@example.com"
DEFAULT_DEMO_PASSWORD = "demo123"
DEFAULT_DEMO_NAME = "demo user"


async def create_demo_user(db: AsyncSession) -> User | None:
    """
    Create a demo user account
    - demo@example.com / demo123
    """
    result = await db.execute(select(User).where(User.email == DEFAULT_DEMO_EMAIL))
    demo_user = result.scalars().first()
    
    if not demo_user:
        demo_user = User(
            email=DEFAULT_DEMO_EMAIL,
            hashed_password=get_password_hash(DEFAULT_DEMO_PASSWORD),
            full_name=DEFAULT_DEMO_NAME,
            is_active=True,
            is_superuser=True,  # Demo users have administrator rights to experience all features
            role="admin",
        )
        db.add(demo_user)
        await db.flush()
        logger.info(f" Create demo account: {DEFAULT_DEMO_EMAIL}")
        return demo_user
    else:
        logger.info(f"Demo account already exists: {DEFAULT_DEMO_EMAIL}")
        return demo_user


async def create_demo_data(db: AsyncSession, user: User) -> None:
    """
    Create demo data for demo users for dashboard display
    """
    # Check if demo data already exists
    result = await db.execute(select(Project).where(Project.owner_id == user.id))
    existing_projects = result.scalars().all()
    if existing_projects:
        logger.info("Demo data already exists, skip creation")
        return
    
    logger.info("Start creating demo data...")
    now = datetime.now(timezone.utc)
    
    # ==================== Create demo project ====================
    projects_data = [
        {
            "name": "E-commerce platform backend",
            "description": "based on Spring Boot E-commerce platform back-end services, including user management, product management, order processing and other modules",
            "source_type": "repository",
            "repository_url": "https://github.com/example/ecommerce-backend",
            "repository_type": "github",
            "default_branch": "main",
            "programming_languages": json.dumps(["Java", "SQL"]),
        },
        {
            "name": "Mobile terminal App",
            "description": "React Native Cross-platform mobile app, support iOS and Android",
            "source_type": "repository",
            "repository_url": "https://github.com/example/mobile-app",
            "repository_type": "github",
            "default_branch": "develop",
            "programming_languages": json.dumps(["TypeScript", "JavaScript"]),
        },
        {
            "name": "Data analysis platform",
            "description": "Python Data analysis and visualization platform, integrating machine learning models",
            "source_type": "zip",
            "repository_url": None,
            "repository_type": "other",
            "default_branch": "main",
            "programming_languages": json.dumps(["Python"]),
        },
        {
            "name": "Microservices gateway",
            "description": "based on Go high performance API Gateway, supports current limiting, fusing, and load balancing",
            "source_type": "repository",
            "repository_url": "https://gitlab.com/example/api-gateway",
            "repository_type": "gitlab",
            "default_branch": "master",
            "programming_languages": json.dumps(["Go"]),
        },
        {
            "name": "Intelligent customer service system",
            "description": "based on NLP An intelligent customer service system that supports multiple rounds of dialogue, intent recognition and knowledge base Q&A",
            "source_type": "repository",
            "repository_url": "https://github.com/example/smart-customer-service",
            "repository_type": "github",
            "default_branch": "main",
            "programming_languages": json.dumps(["Python", "JavaScript"]),
        },
        {
            "name": "Blockchain wallet",
            "description": "Multi-chain cryptocurrency wallet, support ETHBTC Storage and transfer of mainstream currencies",
            "source_type": "zip",
            "repository_url": None,
            "repository_type": "other",
            "default_branch": "main",
            "programming_languages": json.dumps(["Rust", "TypeScript"]),
        },
    ]
    
    projects = []
    for i, pdata in enumerate(projects_data):
        project = Project(
            owner_id=user.id,
            is_active=True,
            created_at=now - timedelta(days=30 - i * 5),
            **pdata
        )
        db.add(project)
        projects.append(project)
    
    await db.flush()
    logger.info(f" Created {len(projects)} demo projects")
    
    # ==================== Create an auditTaskand questions ====================
    tasks_data = [
        # project1: E-commerce platform backend
        {"project_idx": 0, "status": "completed", "days_ago": 25, "files": 156, "lines": 12500, "issues": 23, "score": 72.5},
        {"project_idx": 0, "status": "completed", "days_ago": 15, "files": 162, "lines": 13200, "issues": 18, "score": 78.3},
        {"project_idx": 0, "status": "completed", "days_ago": 5, "files": 168, "lines": 14100, "issues": 12, "score": 85.2},
        # project2: Mobile terminal App
        {"project_idx": 1, "status": "completed", "days_ago": 20, "files": 89, "lines": 8900, "issues": 15, "score": 68.7},
        {"project_idx": 1, "status": "completed", "days_ago": 8, "files": 95, "lines": 9500, "issues": 8, "score": 82.1},
        {"project_idx": 1, "status": "completed", "days_ago": 1, "files": 98, "lines": 9800, "issues": 6, "score": 84.5},
        # project3: Data analysis platform
        {"project_idx": 2, "status": "completed", "days_ago": 12, "files": 45, "lines": 5600, "issues": 9, "score": 76.4},
        {"project_idx": 2, "status": "completed", "days_ago": 2, "files": 52, "lines": 6200, "issues": 5, "score": 88.9},
        # project4: Microservices gateway
        {"project_idx": 3, "status": "completed", "days_ago": 18, "files": 78, "lines": 9200, "issues": 11, "score": 74.8},
        {"project_idx": 3, "status": "failed", "days_ago": 3, "files": 0, "lines": 0, "issues": 0, "score": 0},
        # project5: Intelligent customer service system
        {"project_idx": 4, "status": "completed", "days_ago": 22, "files": 134, "lines": 15800, "issues": 19, "score": 71.2},
        {"project_idx": 4, "status": "completed", "days_ago": 10, "files": 142, "lines": 16500, "issues": 14, "score": 79.6},
        {"project_idx": 4, "status": "completed", "days_ago": 1, "files": 148, "lines": 17200, "issues": 7, "score": 86.8},
        # project6: Blockchain wallet
        {"project_idx": 5, "status": "completed", "days_ago": 16, "files": 67, "lines": 8400, "issues": 16, "score": 65.3},
        {"project_idx": 5, "status": "completed", "days_ago": 6, "files": 72, "lines": 9100, "issues": 9, "score": 77.5},
    ]
    
    tasks = []
    for tdata in tasks_data:
        task_time = now - timedelta(days=tdata["days_ago"])
        task = AuditTask(
            project_id=projects[tdata["project_idx"]].id,
            created_by=user.id,
            task_type="full_scan",
            status=tdata["status"],
            branch_name="main",
            total_files=tdata["files"],
            scanned_files=tdata["files"] if tdata["status"] == "completed" else 0,
            total_lines=tdata["lines"],
            issues_count=tdata["issues"],
            quality_score=tdata["score"],
            started_at=task_time,
            completed_at=task_time + timedelta(minutes=5) if tdata["status"] == "completed" else None,
            created_at=task_time,
        )
        db.add(task)
        tasks.append(task)
    
    await db.flush()
    logger.info(f" Created {len(tasks)} auditTask")
    
    # ==================== Create an audit question ====================
    issue_templates = [
        {"type": "security", "severity": "critical", "title": "SQL injection vulnerability", "file": "UserService.java", "line": 45},
        {"type": "security", "severity": "high", "title": "hardcoded key", "file": "config/secrets.py", "line": 12},
        {"type": "security", "severity": "high", "title": "XSS Cross-site scripting risk", "file": "components/Comment.tsx", "line": 78},
        {"type": "security", "severity": "medium", "title": "Insecure random number generation", "file": "utils/token.go", "line": 23},
        {"type": "bug", "severity": "high", "title": "Null pointer exception risk", "file": "OrderController.java", "line": 156},
        {"type": "bug", "severity": "medium", "title": "Array out-of-bounds access", "file": "DataProcessor.py", "line": 89},
        {"type": "bug", "severity": "low", "title": "unprocessed Promise reject", "file": "api/client.ts", "line": 34},
        {"type": "performance", "severity": "medium", "title": "N+1 query question", "file": "ProductRepository.java", "line": 67},
        {"type": "performance", "severity": "low", "title": "Unnecessary re-rendering", "file": "pages/Dashboard.tsx", "line": 112},
        {"type": "style", "severity": "low", "title": "The function is too long, it is recommended to split it", "file": "services/payment.go", "line": 45},
        {"type": "maintainability", "severity": "medium", "title": "Repeat code blocks", "file": "handlers/auth.go", "line": 78},
        {"type": "maintainability", "severity": "low", "title": "Missing error handling", "file": "utils/http.py", "line": 56},
    ]
    
    issue_count = 0
    for task in tasks:
        if task.status != "completed" or task.issues_count == 0:
            continue
        
        # completed for eachTaskcreate question
        num_issues = min(task.issues_count, len(issue_templates))
        for i in range(num_issues):
            template = issue_templates[i % len(issue_templates)]
            issue = AuditIssue(
                task_id=task.id,
                file_path=f"src/{template['file']}",
                line_number=template["line"] + i * 10,
                issue_type=template["type"],
                severity=template["severity"],
                title=template["title"],
                message=template["title"],
                description=f"in file {template['file']} No. {template['line'] + i * 10} OKfindings {template['title']}, which may lead to security risks or program anomalies.",
                suggestion="It is recommended to conduct a code review and fix this issue. For detailed repair plans, please refer to relevant safety regulations.",
                status="open" if i % 3 != 0 else "resolved",
                resolved_by=user.id if i % 3 == 0 else None,
                resolved_at=now - timedelta(days=i) if i % 3 == 0 else None,
                created_at=task.created_at,
            )
            db.add(issue)
            issue_count += 1
    
    await db.flush()
    logger.info(f" Created {issue_count} audit question")
    
    # ==================== Create instant analysis records ====================
    analyses_data = [
        {"lang": "Python", "issues": 3, "score": 75.5, "days_ago": 10},
        {"lang": "JavaScript", "issues": 5, "score": 68.2, "days_ago": 8},
        {"lang": "Java", "issues": 2, "score": 82.1, "days_ago": 6},
        {"lang": "Go", "issues": 1, "score": 91.3, "days_ago": 4},
        {"lang": "TypeScript", "issues": 4, "score": 72.8, "days_ago": 2},
        {"lang": "Python", "issues": 0, "score": 95.0, "days_ago": 1},
    ]
    
    for adata in analyses_data:
        analysis = InstantAnalysis(
            user_id=user.id,
            language=adata["lang"],
            code_content="# Demo code\nprint('Hello, World!')",
            analysis_result=json.dumps({"issues": [], "summary": "Demonstrate analysis results"}),
            issues_count=adata["issues"],
            quality_score=adata["score"],
            analysis_time=2.5,
            created_at=now - timedelta(days=adata["days_ago"]),
        )
        db.add(analysis)
    
    await db.flush()
    logger.info(f" Created {len(analyses_data)} real-time analysis records")
    
    await db.commit()
    logger.info(" Demo data creation completed")


async def init_db(db: AsyncSession) -> None:
    """
    Initializing database
    """
    logger.info("startInitializing database...")
    
    # Create demo user
    demo_user = await create_demo_user(db)
    
    # Create demo data
    if demo_user:
        await create_demo_data(db, demo_user)
    
    await db.commit()
    
    # Initialize system templates and rules
    try:
        from app.services.init_templates import init_templates_and_rules
        await init_templates_and_rules(db)
    except Exception as e:
        logger.warning(f"Initialization templates and rules skipped: {e}")
    
    logger.info("Database initialized")
