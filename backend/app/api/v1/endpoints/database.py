"""
Database managementAPIendpoint
Provides data export, import, clearing and other functions
"""

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from pydantic import BaseModel
import json
from datetime import datetime, timezone

from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.models.project import Project, ProjectMember
from app.models.audit import AuditTask, AuditIssue
from app.models.analysis import InstantAnalysis
from app.models.user_config import UserConfig

router = APIRouter()


class DatabaseExportResponse(BaseModel):
    """Database export response"""
    export_date: str
    user_id: str
    data: Dict[str, Any]
    
    class Config:
        from_attributes = True


@router.get("/export", response_model=DatabaseExportResponse)
async def export_database(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Export all data of current user
    Includes: projects, tasks, problems, real-time analysis, user configuration
    """
    try:
        # 1. Get all items of user
        projects_result = await db.execute(
            select(Project)
            .where(Project.owner_id == current_user.id)
            .options(selectinload(Project.tasks))
        )
        projects = projects_result.scalars().all()
        
        # 2. Get all tasks of user
        tasks_result = await db.execute(
            select(AuditTask)
            .where(AuditTask.created_by == current_user.id)
            .options(selectinload(AuditTask.issues))
        )
        tasks = tasks_result.scalars().all()
        
        # 3. Get all the user's questions (via task association)
        task_ids = [task.id for task in tasks]
        issues = []
        if task_ids:
            issues_result = await db.execute(
                select(AuditIssue)
                .where(AuditIssue.task_id.in_(task_ids))
            )
            issues = issues_result.scalars().all()
        
        # 4. Get users instant analysis records
        analyses_result = await db.execute(
            select(InstantAnalysis)
            .where(InstantAnalysis.user_id == current_user.id)
        )
        analyses = analyses_result.scalars().all()
        
        # 5. Get user configuration
        config_result = await db.execute(
            select(UserConfig)
            .where(UserConfig.user_id == current_user.id)
        )
        config = config_result.scalar_one_or_none()
        
        # 6. Get the projects the user participated in (as a member)
        members_result = await db.execute(
            select(ProjectMember)
            .where(ProjectMember.user_id == current_user.id)
            .options(selectinload(ProjectMember.project))
        )
        members = members_result.scalars().all()
        
        # 7. Build export data
        export_data = {
            "version": "1.0.0",
            "export_date": datetime.now(timezone.utc).isoformat(),
            "user": {
                "id": current_user.id,
                "email": current_user.email,
                "full_name": current_user.full_name,
            },
            "projects": [
                {
                    "id": p.id,
                    "name": p.name,
                    "description": p.description,
                    "source_type": p.source_type,
                    "repository_url": p.repository_url,
                    "repository_type": p.repository_type,
                    "default_branch": p.default_branch,
                    "programming_languages": json.loads(p.programming_languages) if p.programming_languages else [],
                    "is_active": p.is_active,
                    "created_at": p.created_at.isoformat() if p.created_at else None,
                    "updated_at": p.updated_at.isoformat() if p.updated_at else None,
                }
                for p in projects
            ],
            "tasks": [
                {
                    "id": t.id,
                    "project_id": t.project_id,
                    "task_type": t.task_type,
                    "status": t.status,
                    "branch_name": t.branch_name,
                    "exclude_patterns": json.loads(t.exclude_patterns) if t.exclude_patterns else [],
                    "total_files": t.total_files,
                    "scanned_files": t.scanned_files,
                    "total_lines": t.total_lines,
                    "issues_count": t.issues_count,
                    "quality_score": t.quality_score,
                    "started_at": t.started_at.isoformat() if t.started_at else None,
                    "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in tasks
            ],
            "issues": [
                {
                    "id": i.id,
                    "task_id": i.task_id,
                    "file_path": i.file_path,
                    "line_number": i.line_number,
                    "column_number": i.column_number,
                    "issue_type": i.issue_type,
                    "severity": i.severity,
                    "title": i.title,
                    "message": i.message,
                    "description": i.description,
                    "suggestion": i.suggestion,
                    "code_snippet": i.code_snippet,
                    "ai_explanation": i.ai_explanation,
                    "status": i.status,
                    "created_at": i.created_at.isoformat() if i.created_at else None,
                }
                for i in issues
            ],
            "instant_analyses": [
                {
                    "id": a.id,
                    "language": a.language,
                    "issues_count": a.issues_count,
                    "quality_score": a.quality_score,
                    "analysis_time": a.analysis_time,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in analyses
            ],
            "user_config": {
                "llm_config": json.loads(config.llm_config) if config and config.llm_config else {},
                "other_config": json.loads(config.other_config) if config and config.other_config else {},
            } if config else {},
            "project_members": [
                {
                    "id": m.id,
                    "project_id": m.project_id,
                    "role": m.role,
                    "permissions": json.loads(m.permissions) if m.permissions else {},
                    "joined_at": m.joined_at.isoformat() if m.joined_at else None,
                }
                for m in members
            ],
        }
        
        return DatabaseExportResponse(
            export_date=export_data["export_date"],
            user_id=current_user.id,
            data=export_data
        )
        
    except Exception as e:
        print(f"Failed to export data: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to export data: {str(e)}")


class DatabaseImportRequest(BaseModel):
    """Database import request"""
    data: Dict[str, Any]


@router.post("/import")
async def import_database(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    from JSON File import data
    Note: Importing will merge data and will not delete existing data
    """
    try:
        # Read file contents
        content = await file.read()
        import_data = json.loads(content.decode('utf-8'))
        
        if not isinstance(import_data, dict) or "data" not in import_data:
            raise HTTPException(status_code=400, detail="Invalid import file format")
        
        data = import_data["data"]
        
        # Authenticate userID(You can only import your own data)
        if data.get("user", {}).get("id") != current_user.id:
            raise HTTPException(status_code=403, detail="You can only import your own data")
        
        imported_count = {
            "projects": 0,
            "tasks": 0,
            "issues": 0,
            "analyses": 0,
            "config": 0,
        }
        
        # 1. Import projects (skip existing ones)
        if "projects" in data:
            for p_data in data["projects"]:
                existing = await db.get(Project, p_data.get("id"))
                if not existing:
                    project = Project(
                        id=p_data.get("id"),
                        name=p_data.get("name"),
                        description=p_data.get("description"),
                        source_type=p_data.get("source_type", "repository"),
                        repository_url=p_data.get("repository_url"),
                        repository_type=p_data.get("repository_type"),
                        default_branch=p_data.get("default_branch"),
                        programming_languages=json.dumps(p_data.get("programming_languages", [])),
                        owner_id=current_user.id,
                        is_active=p_data.get("is_active", True) if "is_active" in p_data else (p_data.get("status") != "inactive" if "status" in p_data else True),
                    )
                    db.add(project)
                    imported_count["projects"] += 1
        
        await db.commit()
        
        # 2. Import tasks (need to have a project first)
        if "tasks" in data:
            for t_data in data["tasks"]:
                existing = await db.get(AuditTask, t_data.get("id"))
                if not existing:
                    # Check if the item exists
                    project = await db.get(Project, t_data.get("project_id"))
                    if project:
                        task = AuditTask(
                            id=t_data.get("id"),
                            project_id=t_data.get("project_id"),
                            created_by=current_user.id,
                            task_type=t_data.get("task_type"),
                            status=t_data.get("status", "pending"),
                            branch_name=t_data.get("branch_name"),
                            exclude_patterns=json.dumps(t_data.get("exclude_patterns", [])),
                            scan_config=json.dumps(t_data.get("scan_config", {})),
                            total_files=t_data.get("total_files", 0),
                            scanned_files=t_data.get("scanned_files", 0),
                            total_lines=t_data.get("total_lines", 0),
                            issues_count=t_data.get("issues_count", 0),
                            quality_score=t_data.get("quality_score", 0.0),
                        )
                        db.add(task)
                        imported_count["tasks"] += 1
        
        await db.commit()
        
        # 3. Import issues (need to have tasks first)
        if "issues" in data:
            for i_data in data["issues"]:
                existing = await db.get(AuditIssue, i_data.get("id"))
                if not existing:
                    # Check if the task exists
                    task = await db.get(AuditTask, i_data.get("task_id"))
                    if task:
                        issue = AuditIssue(
                            id=i_data.get("id"),
                            task_id=i_data.get("task_id"),
                            file_path=i_data.get("file_path"),
                            line_number=i_data.get("line_number"),
                            column_number=i_data.get("column_number"),
                            issue_type=i_data.get("issue_type"),
                            severity=i_data.get("severity"),
                            title=i_data.get("title"),
                            message=i_data.get("message"),
                            description=i_data.get("description"),
                            suggestion=i_data.get("suggestion"),
                            code_snippet=i_data.get("code_snippet"),
                            ai_explanation=i_data.get("ai_explanation"),
                            status=i_data.get("status", "open"),
                        )
                        db.add(issue)
                        imported_count["issues"] += 1
        
        await db.commit()
        
        # 4. Import instant analysis
        if "instant_analyses" in data:
            for a_data in data["instant_analyses"]:
                existing = await db.get(InstantAnalysis, a_data.get("id"))
                if not existing:
                    analysis = InstantAnalysis(
                        id=a_data.get("id"),
                        user_id=current_user.id,
                        language=a_data.get("language"),
                        code_content="",
                        analysis_result=json.dumps(a_data.get("analysis_result", {})),
                        issues_count=a_data.get("issues_count", 0),
                        quality_score=a_data.get("quality_score", 0.0),
                        analysis_time=a_data.get("analysis_time", 0.0),
                    )
                    db.add(analysis)
                    imported_count["analyses"] += 1
        
        await db.commit()
        
        # 5. Import user configuration (merge)
        if "user_config" in data and data["user_config"]:
            config_result = await db.execute(
                select(UserConfig)
                .where(UserConfig.user_id == current_user.id)
            )
            config = config_result.scalar_one_or_none()
            
            if not config:
                config = UserConfig(
                    user_id=current_user.id,
                    llm_config=json.dumps(data["user_config"].get("llm_config", {})),
                    other_config=json.dumps(data["user_config"].get("other_config", {})),
                )
                db.add(config)
            else:
                # Merge configuration
                existing_llm = json.loads(config.llm_config) if config.llm_config else {}
                existing_other = json.loads(config.other_config) if config.other_config else {}
                existing_llm.update(data["user_config"].get("llm_config", {}))
                existing_other.update(data["user_config"].get("other_config", {}))
                config.llm_config = json.dumps(existing_llm)
                config.other_config = json.dumps(existing_other)
            
            imported_count["config"] = 1
        
        await db.commit()
        
        return {
            "message": "Data import successful",
            "imported": imported_count
        }
        
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON File format")
    except Exception as e:
        print(f"Import data failed: {e}")
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Import data failed: {str(e)}")


@router.delete("/clear")
async def clear_database(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Clear all data of the current user
    Note: This operation is not reversible, please use it with caution
    """
    try:
        deleted_count = {
            "projects": 0,
            "tasks": 0,
            "issues": 0,
            "analyses": 0,
            "config": 0,
        }
        
        # 1. Delete all questions for user (via task)
        tasks_result = await db.execute(
            select(AuditTask)
            .where(AuditTask.created_by == current_user.id)
        )
        tasks = tasks_result.scalars().all()
        task_ids = [task.id for task in tasks]
        
        if task_ids:
            issues_result = await db.execute(
                select(AuditIssue)
                .where(AuditIssue.task_id.in_(task_ids))
            )
            issues = issues_result.scalars().all()
            for issue in issues:
                await db.delete(issue)
            deleted_count["issues"] = len(issues)
        
        # 2. Delete all tasks for user
        for task in tasks:
            await db.delete(task)
        deleted_count["tasks"] = len(tasks)
        
        # 3. Delete all projects for user
        projects_result = await db.execute(
            select(Project)
            .where(Project.owner_id == current_user.id)
        )
        projects = projects_result.scalars().all()
        for project in projects:
            await db.delete(project)
        deleted_count["projects"] = len(projects)
        
        # 4. Delete user's instant analysis
        analyses_result = await db.execute(
            select(InstantAnalysis)
            .where(InstantAnalysis.user_id == current_user.id)
        )
        analyses = analyses_result.scalars().all()
        for analysis in analyses:
            await db.delete(analysis)
        deleted_count["analyses"] = len(analyses)
        
        # 5. Delete user configuration
        config_result = await db.execute(
            select(UserConfig)
            .where(UserConfig.user_id == current_user.id)
        )
        config = config_result.scalar_one_or_none()
        if config:
            await db.delete(config)
            deleted_count["config"] = 1
        
        # 6. Remove a user's project membership (as a member)
        members_result = await db.execute(
            select(ProjectMember)
            .where(ProjectMember.user_id == current_user.id)
        )
        members = members_result.scalars().all()
        for member in members:
            await db.delete(member)
        
        await db.commit()
        
        return {
            "message": "Data has been cleared",
            "deleted": deleted_count
        }
        
    except Exception as e:
        print(f"Failed to clear data: {e}")
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to clear data: {str(e)}")


class DatabaseStatsResponse(BaseModel):
    """Database statistics response"""
    total_projects: int
    active_projects: int
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    running_tasks: int
    failed_tasks: int
    total_issues: int
    open_issues: int
    resolved_issues: int
    critical_issues: int
    high_issues: int
    medium_issues: int
    low_issues: int
    total_analyses: int
    total_members: int
    has_config: bool


@router.get("/stats", response_model=DatabaseStatsResponse)
async def get_database_stats(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get database statistics for the current user
    """
    try:
        # 1. Project Statistics
        projects_result = await db.execute(
            select(Project)
            .where(Project.owner_id == current_user.id)
        )
        projects = projects_result.scalars().all()
        total_projects = len(projects)
        active_projects = len([p for p in projects if p.is_active])
        
        # 2. Task statistics
        tasks_result = await db.execute(
            select(AuditTask)
            .where(AuditTask.created_by == current_user.id)
        )
        tasks = tasks_result.scalars().all()
        total_tasks = len(tasks)
        completed_tasks = len([t for t in tasks if t.status == "completed"])
        pending_tasks = len([t for t in tasks if t.status == "pending"])
        running_tasks = len([t for t in tasks if t.status == "running"])
        failed_tasks = len([t for t in tasks if t.status == "failed"])
        
        # 3. Problem statistics
        task_ids = [task.id for task in tasks]
        total_issues = 0
        open_issues = 0
        resolved_issues = 0
        critical_issues = 0
        high_issues = 0
        medium_issues = 0
        low_issues = 0
        
        if task_ids:
            issues_result = await db.execute(
                select(AuditIssue)
                .where(AuditIssue.task_id.in_(task_ids))
            )
            issues = issues_result.scalars().all()
            total_issues = len(issues)
            open_issues = len([i for i in issues if i.status == "open"])
            resolved_issues = len([i for i in issues if i.status == "resolved"])
            critical_issues = len([i for i in issues if i.severity == "critical"])
            high_issues = len([i for i in issues if i.severity == "high"])
            medium_issues = len([i for i in issues if i.severity == "medium"])
            low_issues = len([i for i in issues if i.severity == "low"])
        
        # 4. Real-time analysis statistics
        analyses_result = await db.execute(
            select(InstantAnalysis)
            .where(InstantAnalysis.user_id == current_user.id)
        )
        analyses = analyses_result.scalars().all()
        total_analyses = len(analyses)
        
        # 5. Project member statistics
        members_result = await db.execute(
            select(ProjectMember)
            .where(ProjectMember.user_id == current_user.id)
        )
        members = members_result.scalars().all()
        total_members = len(members)
        
        # 6. Configuration check
        config_result = await db.execute(
            select(UserConfig)
            .where(UserConfig.user_id == current_user.id)
        )
        has_config = config_result.scalar_one_or_none() is not None
        
        return DatabaseStatsResponse(
            total_projects=total_projects,
            active_projects=active_projects,
            total_tasks=total_tasks,
            completed_tasks=completed_tasks,
            pending_tasks=pending_tasks,
            running_tasks=running_tasks,
            failed_tasks=failed_tasks,
            total_issues=total_issues,
            open_issues=open_issues,
            resolved_issues=resolved_issues,
            critical_issues=critical_issues,
            high_issues=high_issues,
            medium_issues=medium_issues,
            low_issues=low_issues,
            total_analyses=total_analyses,
            total_members=total_members,
            has_config=has_config,
        )
        
    except Exception as e:
        print(f"Failed to obtain statistics: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to obtain statistics: {str(e)}")


class DatabaseHealthResponse(BaseModel):
    """Database health check response"""
    status: str  # healthy, warning, error
    database_connected: bool
    total_records: int
    last_backup_date: str | None
    issues: List[str]
    warnings: List[str]


@router.get("/health", response_model=DatabaseHealthResponse)
async def check_database_health(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Check database health status
    """
    try:
        issues = []
        warnings = []
        database_connected = True
        total_records = 0
        last_backup_date = None
        
        # 1. Check database connection
        try:
            await db.execute(select(1))
        except Exception as e:
            database_connected = False
            issues.append(f"Database connection failed: {str(e)}")
        
        if database_connected:
            # 2. Statistics total number of records
            try:
                projects_count = len((await db.execute(
                    select(Project).where(Project.owner_id == current_user.id)
                )).scalars().all())
                
                tasks_count = len((await db.execute(
                    select(AuditTask).where(AuditTask.created_by == current_user.id)
                )).scalars().all())
                
                analyses_count = len((await db.execute(
                    select(InstantAnalysis).where(InstantAnalysis.user_id == current_user.id)
                )).scalars().all())
                
                total_records = projects_count + tasks_count + analyses_count
            except Exception as e:
                warnings.append(f"An error occurred while counting records: {str(e)}")
            
            # 3. Check data integrity
            try:
                # Check for orphaned tasks (project does not exist)
                tasks_result = await db.execute(
                    select(AuditTask).where(AuditTask.created_by == current_user.id)
                )
                tasks = tasks_result.scalars().all()
                orphan_tasks = 0
                for task in tasks:
                    project = await db.get(Project, task.project_id)
                    if not project:
                        orphan_tasks += 1
                
                if orphan_tasks > 0:
                    warnings.append(f"discover {orphan_tasks} Orphaned tasks (the associated project does not exist)")
                
                # Check for orphaned issues (task does not exist)
                if tasks:
                    task_ids = [task.id for task in tasks]
                    issues_result = await db.execute(
                        select(AuditIssue).where(AuditIssue.task_id.in_(task_ids))
                    )
                    issues_list = issues_result.scalars().all()
                    orphan_issues = 0
                    for issue in issues_list:
                        task = await db.get(AuditTask, issue.task_id)
                        if not task:
                            orphan_issues += 1
                    
                    if orphan_issues > 0:
                        warnings.append(f"discover {orphan_issues} an isolated problem (the associated task does not exist)")
            except Exception as e:
                warnings.append(f"Error occurred during data integrity check: {str(e)}")
        
        # 4. Determine health status
        if not database_connected or issues:
            status = "error"
        elif warnings:
            status = "warning"
        else:
            status = "healthy"
        
        return DatabaseHealthResponse(
            status=status,
            database_connected=database_connected,
            total_records=total_records,
            last_backup_date=last_backup_date,
            issues=issues,
            warnings=warnings,
        )
        
    except Exception as e:
        print(f"Health check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")

