"""
ZIPFile storage service
for managing projectsZIPFile persistent storage
"""

import os
import shutil
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

from app.core.config import settings


def get_zip_storage_path() -> Path:
    """Get the ZIP file storage directory"""
    path = Path(settings.ZIP_STORAGE_PATH)
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_project_zip_path(project_id: str) -> Path:
    """Get the project ZIP file path"""
    return get_zip_storage_path() / f"{project_id}.zip"


def get_project_zip_meta_path(project_id: str) -> Path:
    """Get the project ZIP file metadata path"""
    return get_zip_storage_path() / f"{project_id}.meta"


async def save_project_zip(project_id: str, file_path: str, original_filename: str) -> dict:
    """
    Save projectZIPdocument
    
    Args:
        project_id: projectID
        file_path: Temporary file path
        original_filename: original file name
        
    Returns:
        File metadata
    """
    target_path = get_project_zip_path(project_id)
    meta_path = get_project_zip_meta_path(project_id)
    
    # Copy files to storage directory
    shutil.copy2(file_path, target_path)
    
    # Get file size
    file_size = os.path.getsize(target_path)
    
    # Save metadata
    meta = {
        "original_filename": original_filename,
        "file_size": file_size,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id
    }
    
    import json
    with open(meta_path, 'w') as f:
        json.dump(meta, f)
    
    print(f" ZIP file saved: {project_id} ({file_size / 1024 / 1024:.2f} MB)")
    
    return meta


async def load_project_zip(project_id: str) -> Optional[str]:
    """
    Load projectZIPfile path
    
    Args:
        project_id: projectID
        
    Returns:
        ZIPFile path, if it does not exist returnNone
    """
    zip_path = get_project_zip_path(project_id)
    
    if zip_path.exists():
        return str(zip_path)
    
    return None


async def get_project_zip_meta(project_id: str) -> Optional[dict]:
    """
    Get projectZIPFile metadata
    
    Args:
        project_id: projectID
        
    Returns:
        Metadata dictionary, returned if it does not existNone
    """
    meta_path = get_project_zip_meta_path(project_id)
    
    if not meta_path.exists():
        return None
    
    import json
    with open(meta_path, 'r') as f:
        return json.load(f)


async def delete_project_zip(project_id: str) -> bool:
    """
    Delete projectZIPdocument
    
    Args:
        project_id: projectID
        
    Returns:
        Deleted successfully or not
    """
    zip_path = get_project_zip_path(project_id)
    meta_path = get_project_zip_meta_path(project_id)
    
    deleted = False
    
    if zip_path.exists():
        os.remove(zip_path)
        deleted = True
        print(f" Deleted ZIP file: {project_id}")
    
    if meta_path.exists():
        os.remove(meta_path)
    
    return deleted


async def has_project_zip(project_id: str) -> bool:
    """
    Check if the item hasZIPdocument
    
    Args:
        project_id: projectID
        
    Returns:
        existsZIPdocument
    """
    zip_path = get_project_zip_path(project_id)
    return zip_path.exists()
