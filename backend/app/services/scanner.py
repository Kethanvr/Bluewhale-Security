"""
Warehouse scanning service - supportGitHub, GitLab and Gitea warehouse scan
"""

import asyncio
import re
import httpx
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from urllib.parse import urlparse, quote
from sqlalchemy.ext.asyncio import AsyncSession

from app.utils.repo_utils import parse_repository_url
from app.models.audit import AuditTask, AuditIssue
from app.models.project import Project
from app.services.llm.service import LLMService
from app.core.config import settings


def is_rate_limited_error(error: Exception) -> bool:
    """Detect provider rate limiting / quota errors from typed and untyped exceptions."""
    status_code = getattr(error, 'status_code', None)
    if status_code == 429:
        return True

    raw = str(error).lower()
    return any(token in raw for token in [
        'rate limit',
        'resource_exhausted',
        'quota exceeded',
        '429',
    ])


def extract_retry_after_seconds(error: Exception) -> Optional[float]:
    """Extract retry delay from provider messages when available."""
    candidates = [str(error), str(getattr(error, 'api_response', '') or '')]
    patterns = [
        r'retry in\s+([0-9]+(?:\.[0-9]+)?)s',
        r'"retryDelay"\s*:\s*"([0-9]+)s"',
    ]

    for text in candidates:
        if not text:
            continue
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                try:
                    return float(match.group(1))
                except Exception:
                    continue
    return None


def get_analysis_config(user_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Get analysis configuration parameters (use user configuration first, then system configuration)

    Returns:
        A dictionary containing the following fields:
        - max_analyze_files: Maximum number of analysis files
        - llm_concurrency: LLM Number of concurrencies
        - llm_gap_ms: LLM Request interval (milliseconds)
    """
    other_config = (user_config or {}).get('otherConfig', {})

    return {
        'max_analyze_files': other_config.get('maxAnalyzeFiles') or settings.MAX_ANALYZE_FILES,
        'llm_concurrency': other_config.get('llmConcurrency') or settings.LLM_CONCURRENCY,
        'llm_gap_ms': other_config.get('llmGapMs') or settings.LLM_GAP_MS,
    }


# Supported text file extensions
TEXT_EXTENSIONS = [
    ".js", ".ts", ".tsx", ".jsx", ".py", ".java", ".go", ".rs", 
    ".cpp", ".c", ".h", ".cc", ".hh", ".cs", ".php", ".rb", 
    ".kt", ".swift", ".sql", ".sh", ".json", ".yml", ".yaml"
]

# Excluded directory and file patterns
EXCLUDE_PATTERNS = [
    "node_modules/", "vendor/", "dist/", "build/", ".git/",
    "__pycache__/", ".pytest_cache/", "coverage/", ".nyc_output/",
    ".vscode/", ".idea/", ".vs/", "target/", "out/",
    "__MACOSX/", ".DS_Store", "package-lock.json", "yarn.lock",
    "pnpm-lock.yaml", ".min.js", ".min.css", ".map"
]


def is_text_file(path: str) -> bool:
    """Check if it is a text file"""
    return any(path.lower().endswith(ext) for ext in TEXT_EXTENSIONS)


def should_exclude(path: str, exclude_patterns: List[str] = None) -> bool:
    """Check if the file should be excluded"""
    all_patterns = EXCLUDE_PATTERNS + (exclude_patterns or [])
    return any(pattern in path for pattern in all_patterns)


def get_language_from_path(path: str) -> str:
    """Get language type from file path"""
    ext = path.split('.')[-1].lower() if '.' in path else ''
    language_map = {
        'js': 'javascript', 'jsx': 'javascript',
        'ts': 'typescript', 'tsx': 'typescript',
        'py': 'python', 'java': 'java', 'go': 'go',
        'rs': 'rust', 'cpp': 'cpp', 'c': 'cpp',
        'cc': 'cpp', 'h': 'cpp', 'hh': 'cpp',
        'cs': 'csharp', 'php': 'php', 'rb': 'ruby',
        'kt': 'kotlin', 'swift': 'swift'
    }
    return language_map.get(ext, 'text')


class TaskControlManager:
    """Taskcontrol manager - Used to cancel a runningTask"""
    
    def __init__(self):
        self._cancelled_tasks: set = set()
    
    def cancel_task(self, task_id: str):
        """CancelTask"""
        self._cancelled_tasks.add(task_id)
        print(f" Task {task_id} Marked for cancellation")
    
    def is_cancelled(self, task_id: str) -> bool:
        """examineTaskWhether it was canceled"""
        return task_id in self._cancelled_tasks
    
    def cleanup_task(self, task_id: str):
        """Cleanup completedTaskcontrol status"""
        self._cancelled_tasks.discard(task_id)


# overall situationTaskcontroller
task_control = TaskControlManager()


async def github_api(url: str, token: str = None) -> Any:
    """callGitHub API"""
    headers = {"Accept": "application/vnd.github+json"}
    t = token or settings.GITHUB_TOKEN
    if t:
        headers["Authorization"] = f"Bearer {t}"
    
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=headers)
        if response.status_code == 403:
            raise Exception("GitHub API 403: Please configure GITHUB_TOKEN Or confirm warehouse permissions/frequency limit")
        if response.status_code != 200:
            raise Exception(f"GitHub API {response.status_code}: {url}")
        return response.json()



async def gitea_api(url: str, token: str = None) -> Any:
    """callGitea API"""
    headers = {"Content-Type": "application/json"}
    t = token or settings.GITEA_TOKEN
    if t:
        headers["Authorization"] = f"token {t}"
    
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=headers)
        if response.status_code == 401:
            raise Exception("Gitea API 401: Please configure GITEA_TOKEN Or confirm warehouse permissions")
        if response.status_code == 403:
            raise Exception("Gitea API 403: Please confirm the warehouse permissions/frequency limit")
        if response.status_code != 200:
            raise Exception(f"Gitea API {response.status_code}: {url}")
        return response.json()


async def gitlab_api(url: str, token: str = None) -> Any:
    """callGitLab API"""
    headers = {"Content-Type": "application/json"}
    t = token or settings.GITLAB_TOKEN
    if t:
        headers["PRIVATE-TOKEN"] = t
    
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=headers)
        if response.status_code == 401:
            raise Exception("GitLab API 401: Please configure GITLAB_TOKEN Or confirm warehouse permissions")
        if response.status_code == 403:
            raise Exception("GitLab API 403: Please confirm the warehouse permissions/frequency limit")
        if response.status_code != 200:
            raise Exception(f"GitLab API {response.status_code}: {url}")
        return response.json()


async def fetch_file_content(url: str, headers: Dict[str, str] = None) -> Optional[str]:
    """Get file content"""
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.get(url, headers=headers or {})
            if response.status_code == 200:
                return response.text
        except Exception as e:
            print(f"Failed to get file content: {url}, mistake: {e}")
    return None


async def get_github_branches(repo_url: str, token: str = None) -> List[str]:
    """getGitHubWarehouse branch list"""
    repo_info = parse_repository_url(repo_url, "github")
    owner, repo = repo_info['owner'], repo_info['repo']
    
    branches_url = f"https://api.github.com/repos/{owner}/{repo}/branches?per_page=100"
    branches_data = await github_api(branches_url, token)
    
    return [b["name"] for b in branches_data]





async def get_gitea_branches(repo_url: str, token: str = None) -> List[str]:
    """getGiteaWarehouse branch list"""
    repo_info = parse_repository_url(repo_url, "gitea")
    base_url = repo_info['base_url'] # This is {base}/api/v1
    owner, repo = repo_info['owner'], repo_info['repo']
    
    branches_url = f"{base_url}/repos/{owner}/{repo}/branches"
    branches_data = await gitea_api(branches_url, token)
    
    return [b["name"] for b in branches_data]


async def get_gitlab_branches(repo_url: str, token: str = None) -> List[str]:
    """getGitLabWarehouse branch list"""
    parsed = urlparse(repo_url)
    
    extracted_token = token
    if parsed.username:
        if parsed.username == 'oauth2' and parsed.password:
            extracted_token = parsed.password
        elif parsed.username and not parsed.password:
            extracted_token = parsed.username
    
    repo_info = parse_repository_url(repo_url, "gitlab")
    base_url = repo_info['base_url']
    project_path = quote(repo_info['project_path'], safe='')
    
    branches_url = f"{base_url}/projects/{project_path}/repository/branches?per_page=100"
    branches_data = await gitlab_api(branches_url, extracted_token)
    
    return [b["name"] for b in branches_data]


async def get_github_files(repo_url: str, branch: str, token: str = None, exclude_patterns: List[str] = None) -> List[Dict[str, str]]:
    """getGitHubWarehouse file list"""
    # Parse warehouseURL
    repo_info = parse_repository_url(repo_url, "github")
    owner, repo = repo_info['owner'], repo_info['repo']
    
    # Get the warehouse file tree
    tree_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{quote(branch)}?recursive=1"
    tree_data = await github_api(tree_url, token)
    
    files = []
    for item in tree_data.get("tree", []):
        if item.get("type") == "blob" and is_text_file(item["path"]) and not should_exclude(item["path"], exclude_patterns):
            size = item.get("size", 0)
            if size <= settings.MAX_FILE_SIZE_BYTES:
                files.append({
                    "path": item["path"],
                    "url": f"https://raw.githubusercontent.com/{owner}/{repo}/{quote(branch)}/{item['path']}"
                })
    
    return files


async def get_gitlab_files(repo_url: str, branch: str, token: str = None, exclude_patterns: List[str] = None) -> List[Dict[str, str]]:
    """getGitLabWarehouse file list"""
    parsed = urlparse(repo_url)
    
    # fromURLextracted fromtoken(if present)
    extracted_token = token
    if parsed.username:
        if parsed.username == 'oauth2' and parsed.password:
            extracted_token = parsed.password
        elif parsed.username and not parsed.password:
            extracted_token = parsed.username
    
    # Parse project path
    repo_info = parse_repository_url(repo_url, "gitlab")
    base_url = repo_info['base_url'] # {base}/api/v4
    project_path = quote(repo_info['project_path'], safe='')
    
    # Get the warehouse file tree
    tree_url = f"{base_url}/projects/{project_path}/repository/tree?ref={quote(branch)}&recursive=true&per_page=100"
    tree_data = await gitlab_api(tree_url, extracted_token)
    
    files = []
    for item in tree_data:
        if item.get("type") == "blob" and is_text_file(item["path"]) and not should_exclude(item["path"], exclude_patterns):
            files.append({
                "path": item["path"],
                "url": f"{base_url}/projects/{project_path}/repository/files/{quote(item['path'], safe='')}/raw?ref={quote(branch)}",
                "token": extracted_token
            })
    
    return files



async def get_gitea_files(repo_url: str, branch: str, token: str = None, exclude_patterns: List[str] = None) -> List[Dict[str, str]]:
    """getGiteaWarehouse file list"""
    repo_info = parse_repository_url(repo_url, "gitea")
    base_url = repo_info['base_url']
    owner, repo = repo_info['owner'], repo_info['repo']
    
    # Gitea tree API: GET /repos/{owner}/{repo}/git/trees/{sha}?recursive=1
    # You can directly use the branch name assha
    tree_url = f"{base_url}/repos/{owner}/{repo}/git/trees/{quote(branch)}?recursive=1"
    tree_data = await gitea_api(tree_url, token)
    
    files = []
    for item in tree_data.get("tree", []):
         # Gitea API returns 'type': 'blob' for files
        if item.get("type") == "blob" and is_text_file(item["path"]) and not should_exclude(item["path"], exclude_patterns):
            # useAPI raw endpoint: GET /repos/{owner}/{repo}/raw/{filepath}?ref={branch}
             files.append({
                "path": item["path"],
                "url": f"{base_url}/repos/{owner}/{repo}/raw/{quote(item['path'])}?ref={quote(branch)}",
                "token": token # transfertokenso thatfetch_file_contentuse
            })
    
    return files
async def scan_repo_task(task_id: str, db_session_factory, user_config: dict = None):
    """
    Backend warehouse scanTask
    
    Args:
        task_id: TaskID
        db_session_factory: Database session factory
        user_config: User configuration dictionary (containsllmConfigandotherConfig
    """
    async with db_session_factory() as db:
        task = await db.get(AuditTask, task_id)
        if not task:
            return

        try:
            # 1. Update status is running
            task.status = "running"
            task.started_at = datetime.now(timezone.utc)
            await db.commit()
            
            # Create a user-configuredLLMService instance
            llm_service = LLMService(user_config=user_config or {})

            # 2. Get project information
            project = await db.get(Project, task.project_id)
            if not project:
                raise Exception("Project not found")
            
            # Check item type - Only warehouse type projects are supported
            source_type = getattr(project, 'source_type', 'repository')
            if source_type == 'zip':
                raise Exception("ZIPType items please useZIPUpload scanning interface")
            
            if not project.repository_url:
                raise Exception("Warehouse address does not exist")

            repo_url = project.repository_url
            branch = task.branch_name or project.default_branch or "main"
            repo_type = project.repository_type or "other"
            
            # parseTaskexclusion pattern
            import json as json_module
            task_exclude_patterns = []
            if task.exclude_patterns:
                try:
                    task_exclude_patterns = json_module.loads(task.exclude_patterns)
                except:
                    pass

            print(f" Start scanning the warehouse: {repo_url}, branch: {branch}, type: {repo_type}, source: {source_type}")
            if task_exclude_patterns:
                print(f" exclude pattern: {task_exclude_patterns}")

            # 3. Get file list
            # Read from user configuration GitHub/GitLab Token(Use user configuration first, then system configuration)
            user_other_config = (user_config or {}).get('otherConfig', {})
            github_token = user_other_config.get('githubToken') or settings.GITHUB_TOKEN
            gitlab_token = user_other_config.get('gitlabToken') or settings.GITLAB_TOKEN
            gitea_token = user_other_config.get('giteaToken') or settings.GITEA_TOKEN

            

            # getSSHPrivate key (if configured)
            ssh_private_key = None
            if 'sshPrivateKey' in user_other_config:
                from app.core.encryption import decrypt_sensitive_data
                ssh_private_key = decrypt_sensitive_data(user_other_config['sshPrivateKey'])

            files: List[Dict[str, str]] = []
            extracted_gitlab_token = None

            # Check if it isSSH URL
            from app.services.git_ssh_service import GitSSHOperations
            is_ssh_url = GitSSHOperations.is_ssh_url(repo_url)

            if is_ssh_url:
                # useSSHHow to get files
                if not ssh_private_key:
                    raise Exception("Warehouse useSSH URL, but not configuredSSHkey. Please generate and configure firstSSHkey.")

                print(f" useSSHHow to access the warehouse: {repo_url}")
                try:
                    files_with_content = GitSSHOperations.get_repo_files_via_ssh(
                        repo_url, ssh_private_key, branch, task_exclude_patterns
                    )
                    # Convert to unified format
                    files = [{'path': f['path'], 'content': f['content']} for f in files_with_content]
                    actual_branch = branch
                    print(f" passSSHsuccessfully obtained {len(files)} files")
                except Exception as e:
                    raise Exception(f"SSHFailed to obtain warehouse file: {str(e)}")
            else:
                # useAPIMethod to obtain files (original logic)
                # Build branch attempt order (branch downgrade mechanism)
                branches_to_try = [branch]
                if project.default_branch and project.default_branch != branch:
                    branches_to_try.append(project.default_branch)
                for common_branch in ["main", "master"]:
                    if common_branch not in branches_to_try:
                        branches_to_try.append(common_branch)

                actual_branch = branch  # actual branch used
                last_error = None

                for try_branch in branches_to_try:
                    try:
                        print(f" Try to get branch {try_branch} file list...")
                        if repo_type == "github":
                            files = await get_github_files(repo_url, try_branch, github_token, task_exclude_patterns)
                        elif repo_type == "gitlab":
                            files = await get_gitlab_files(repo_url, try_branch, gitlab_token, task_exclude_patterns)
                            # GitLabThe file may havetoken
                            if files and 'token' in files[0]:
                                extracted_gitlab_token = files[0].get('token')
                        elif repo_type == "gitea":
                            files = await get_gitea_files(repo_url, try_branch, gitea_token, task_exclude_patterns)
                        else:
                            raise Exception("Unsupported warehouse type, only supported GitHub, GitLab and Gitea storehouse")

                        if files:
                            actual_branch = try_branch
                            if try_branch != branch:
                                print(f" branch {branch} Does not exist or is inaccessible, downgraded to branch {try_branch}")
                            break
                    except Exception as e:
                        last_error = str(e)
                        print(f" get branch {try_branch} fail: {last_error[:100]}")
                        continue

                if not files:
                    error_msg = f"Unable to get repository files, all branch attempts failed"
                    if last_error:
                        if "404" in last_error or "Not Found" in last_error:
                            error_msg = f"The repository or branch does not exist: {branch}"
                        elif "401" in last_error or "403" in last_error:
                            error_msg = "No access, please check Token Configuration"
                        else:
                            error_msg = f"Failed to get file: {last_error[:100]}"
                    raise Exception(error_msg)

            print(f" Successfully acquired branch {actual_branch} file list")

            # Get analysis configuration (user configuration is preferred)
            analysis_config = get_analysis_config(user_config)
            max_analyze_files = analysis_config['max_analyze_files']
            llm_gap_ms = analysis_config['llm_gap_ms']
            llm_rate_limit_retries = int((user_config or {}).get('otherConfig', {}).get('llmRateLimitRetries') or 3)

            # Limit the number of files
            # If specific files are specified, only those files are analyzed
            target_files = (user_config or {}).get('scan_config', {}).get('file_paths', [])
            if target_files:
                print(f" Specify analysis {len(target_files)} files")
                files = [f for f in files if f['path'] in target_files]
            elif max_analyze_files > 0:
                files = files[:max_analyze_files]

            task.total_files = len(files)
            await db.commit()

            print(f" Get {len(files)} file, start analyzing (Maximum number of files: {max_analyze_files}, Request interval: {llm_gap_ms}ms)")

            # 4. Analyze files
            total_issues = 0
            total_lines = 0
            quality_scores = []
            scanned_files = 0
            failed_files = 0
            skipped_files = 0  # Skipped files (empty files, too large, etc.)
            consecutive_failures = 0
            MAX_CONSECUTIVE_FAILURES = 5

            for file_info in files:
                # Check if canceled
                if task_control.is_cancelled(task_id):
                    print(f" Task {task_id} Canceled by user")
                    task.status = "cancelled"
                    task.completed_at = datetime.now(timezone.utc)
                    await db.commit()
                    task_control.cleanup_task(task_id)
                    return

                # Check the number of consecutive failures
                if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                    print(f" Task {task_id}: consecutive failures {consecutive_failures} times, stop analysis")
                    raise Exception(f"consecutive failures {consecutive_failures} times, maybe LLM API Service exception")

                try:
                    # Get file content

                    if is_ssh_url:
                        # SSHThe method already contains the file contents
                        content = file_info.get('content', '')
                        print(f" ProcessingSSHdocument: {file_info['path']}")
                    else:
                        headers = {}
                        # Use the extracted token or user configured token
                        
                        if repo_type == "gitlab":
                            token_to_use = file_info.get('token') or gitlab_token
                            if token_to_use:
                                headers["PRIVATE-TOKEN"] = token_to_use
                        elif repo_type == "gitea":
                            token_to_use = file_info.get('token') or gitea_token
                            if token_to_use:
                                headers["Authorization"] = f"token {token_to_use}"
                        elif repo_type == "github":
                            # GitHub raw URL It is also a direct download, usuallypublicunnecessarytokenprivateneed
                            # GitHub raw user content url: raw.githubusercontent.com
                            if github_token:
                                headers["Authorization"] = f"Bearer {github_token}"
                        
                        print(f" Fetching file: {file_info['path']}")
                        content = await fetch_file_content(file_info["url"], headers)

                    if not content or not content.strip():
                        print(f" The file content is empty, skip: {file_info['path']}")
                        skipped_files += 1
                        continue
                    
                    if len(content) > settings.MAX_FILE_SIZE_BYTES:
                        print(f" File too large, skipped: {file_info['path']}")
                        skipped_files += 1
                        continue
                    
                    file_lines = content.split('\n')
                    total_lines = len(file_lines) + 1
                    language = get_language_from_path(file_info["path"])
                    
                    print(f" Running LLM analysis: {file_info['path']} ({language}, {len(content)} bytes)")
                    # LLManalyze - Supports rule sets and prompt word templates
                    scan_config = (user_config or {}).get('scan_config', {})
                    rule_set_id = scan_config.get('rule_set_id')
                    prompt_template_id = scan_config.get('prompt_template_id')

                    analysis = None
                    for attempt in range(llm_rate_limit_retries + 1):
                        try:
                            if rule_set_id or prompt_template_id:
                                analysis = await llm_service.analyze_code_with_rules(
                                    content, language,
                                    rule_set_id=rule_set_id,
                                    prompt_template_id=prompt_template_id,
                                    db_session=db
                                )
                            else:
                                analysis = await llm_service.analyze_code(content, language)
                            break
                        except Exception as llm_error:
                            if is_rate_limited_error(llm_error) and attempt < llm_rate_limit_retries:
                                retry_after = extract_retry_after_seconds(llm_error)
                                base_delay = max(llm_gap_ms / 1000.0, 2.0 * (2 ** attempt))
                                wait_seconds = max(base_delay, retry_after or 0)
                                print(
                                    f" LLM rate-limited for {file_info['path']} (attempt {attempt + 1}/{llm_rate_limit_retries + 1}). "
                                    f"Retrying in {wait_seconds:.1f}s..."
                                )
                                await asyncio.sleep(wait_seconds)
                                continue
                            raise

                    if analysis is None:
                        raise Exception("LLM analysis returned no result after retries")
                    print(f" LLM Analysis complete: {file_info['path']}")
                    
                    # Check again for cancellation (LLMAfter analysis)
                    if task_control.is_cancelled(task_id):
                        print(f" Task {task_id} existLLMCanceled after analysis")
                        task.status = "cancelled"
                        task.completed_at = datetime.now(timezone.utc)
                        await db.commit()
                        task_control.cleanup_task(task_id)
                        return
                    
                    # save question
                    issues = analysis.get("issues", [])
                    for issue in issues:
                        line_num = issue.get("line", 1)
                        
                        # Robust code snippet extraction logic
                        # priority use LLM The returned fragment, if empty is extracted from the source code
                        code_snippet = issue.get("code_snippet")
                        if not code_snippet or len(code_snippet.strip()) < 5:
                            # Extract context from source code (before and after2OK)
                            try:
                                # line_num yes 1-based
                                idx = max(0, int(line_num) - 1)
                                start = max(0, idx - 2)
                                end = min(len(file_lines), idx + 3)
                                code_snippet = '\n'.join(file_lines[start:end])
                            except Exception:
                                code_snippet = ""

                        audit_issue = AuditIssue(
                            task_id=task.id,
                            file_path=file_info["path"],
                            line_number=line_num,
                            column_number=issue.get("column"),
                            issue_type=issue.get("type", "maintainability"),
                            severity=issue.get("severity", "low"),
                            title=issue.get("title", "Issue"),
                            message=issue.get("description") or issue.get("title", "Issue"),
                            suggestion=issue.get("suggestion"),
                            code_snippet=code_snippet,
                            ai_explanation=issue.get("ai_explanation"),
                            status="open"
                        )
                        db.add(audit_issue)
                        total_issues += 1
                    
                    if "quality_score" in analysis:
                        quality_scores.append(analysis["quality_score"])
                    
                    consecutive_failures = 0  # Reset after success
                    scanned_files += 1
                    
                    # renewProgress
                    task.scanned_files = scanned_files
                    task.total_lines = total_lines
                    task.issues_count = total_issues
                    await db.commit()
                    
                    print(f" Task {task_id}: Progress {scanned_files}/{len(files)} ({int(scanned_files/len(files)*100)}%)")
                    
                    # Request interval
                    await asyncio.sleep(llm_gap_ms / 1000)
                    
                except Exception as file_error:
                    failed_files += 1
                    consecutive_failures += 1
                    # Print detailed error information
                    import traceback
                    print(f" Failed to parse file ({file_info['path']}): {file_error}")
                    print(f"   Error type: {type(file_error).__name__}")
                    print(f"   Details: {traceback.format_exc()}")
                    await asyncio.sleep(llm_gap_ms / 1000)

            # 5. FinishTask
            avg_quality_score = sum(quality_scores) / len(quality_scores) if quality_scores else 100.0
            
            # judgeTaskstate
            # If all files are skipped (empty files, etc.), mark as complete but give a prompt
            if len(files) > 0 and scanned_files == 0 and skipped_files == len(files):
                task.status = "completed"
                task.completed_at = datetime.now(timezone.utc)
                task.scanned_files = 0
                task.total_lines = 0
                task.issues_count = 0
                task.quality_score = 100.0
                await db.commit()
                print(f" Task {task_id} Finish: all {len(files)} All files are empty or skipped and no analysis is required.")
            # If there are files to analyze but all failed (LLMcall failed), marked as failed
            elif len(files) > 0 and scanned_files == 0 and failed_files > 0:
                task.status = "failed"
                task.completed_at = datetime.now(timezone.utc)
                task.scanned_files = 0
                task.total_lines = total_lines
                task.issues_count = 0
                task.quality_score = 0
                await db.commit()
                print(f" Task {task_id} fail: {failed_files} File analysis failed, please check LLM API Configuration")
            else:
                task.status = "completed"
                task.completed_at = datetime.now(timezone.utc)
                task.scanned_files = scanned_files
                task.total_lines = total_lines
                task.issues_count = total_issues
                task.quality_score = avg_quality_score
                await db.commit()
                print(f" Task {task_id} Finish: scanning {scanned_files} files, findings {total_issues} questions, quality points {avg_quality_score:.1f}")
            task_control.cleanup_task(task_id)

        except Exception as e:
            print(f" Scan failed: {e}")
            task.status = "failed"
            task.completed_at = datetime.now(timezone.utc)
            await db.commit()
            task_control.cleanup_task(task_id)
