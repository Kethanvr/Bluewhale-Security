"""
SSHKey managementAPIendpoint
"""

import logging
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from pydantic import BaseModel
import json

from app.api import deps
from app.db.session import get_db
from app.models.user import User
from app.models.user_config import UserConfig
from app.services.git_ssh_service import SSHKeyService, GitSSHOperations, clear_known_hosts
from app.core.encryption import encrypt_sensitive_data, decrypt_sensitive_data

router = APIRouter()
logger = logging.getLogger(__name__)


# Schemas
class SSHKeyGenerateResponse(BaseModel):
    public_key: str
    message: str


class SSHKeyResponse(BaseModel):
    has_key: bool
    public_key: Optional[str] = None
    fingerprint: Optional[str] = None


class SSHKeyTestRequest(BaseModel):
    repo_url: str


class SSHKeyTestResponse(BaseModel):
    success: bool
    message: str
    output: Optional[str] = None


@router.post("/generate", response_model=SSHKeyGenerateResponse)
async def generate_ssh_key(
    *,
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    generate newSSHkey pair

    generateRSA 4096FormattedSSHKey pair, the private key is encrypted and stored in the user configuration, and the public key is returned to the user
    """
    try:
        # generateSSHkey pair (RSA 4096)
        private_key, public_key = SSHKeyService.generate_rsa_key(key_size=4096)

        # Get or create user configuration
        result = await db.execute(
            select(UserConfig).where(UserConfig.user_id == current_user.id)
        )
        user_config = result.scalar_one_or_none()

        if not user_config:
            user_config = UserConfig(
                user_id=current_user.id,
                llm_config="{}",
                other_config="{}"
            )
            db.add(user_config)

        # parse existingother_config
        other_config = json.loads(user_config.other_config) if user_config.other_config else {}

        # Encrypt and store private key
        encrypted_private_key = encrypt_sensitive_data(private_key)
        other_config['sshPrivateKey'] = encrypted_private_key
        other_config['sshPublicKey'] = public_key  # Check cancellation status again after execution

        # Update configuration
        user_config.other_config = json.dumps(other_config)

        await db.commit()

        # Calculate public key fingerprint
        fingerprint = SSHKeyService.get_public_key_fingerprint(public_key)

        return {
            "public_key": public_key,
            "fingerprint": fingerprint,
            "message": "SSHKey generation successful, please add the public key to yourGitHub/GitLabAccount"
        }

    except Exception as e:
        logger.error(f"Failed to generate SSH key for user {current_user.id}: {e}")
        raise HTTPException(status_code=500, detail="generateSSHKey failed, please try again later")


@router.get("/", response_model=SSHKeyResponse)
async def get_ssh_key(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get the current user'sSSHpublic key
    """
    try:
        # Get user configuration
        result = await db.execute(
            select(UserConfig).where(UserConfig.user_id == current_user.id)
        )
        user_config = result.scalar_one_or_none()

        if not user_config or not user_config.other_config:
            return {"has_key": False}

        # Parse configuration
        other_config = json.loads(user_config.other_config)

        if 'sshPublicKey' in other_config:
            public_key = other_config['sshPublicKey']
            fingerprint = SSHKeyService.get_public_key_fingerprint(public_key)

            return {
                "has_key": True,
                "public_key": public_key,
                "fingerprint": fingerprint
            }
        else:
            return {"has_key": False}

    except Exception as e:
        logger.error(f"Failed to get SSH key for user {current_user.id}: {e}")
        raise HTTPException(status_code=500, detail="getSSHKey failed, please try again later")


@router.delete("/")
async def delete_ssh_key(
    db: AsyncSession = Depends(get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Delete the current user'sSSHkey
    """
    try:
        # Get user configuration
        result = await db.execute(
            select(UserConfig).where(UserConfig.user_id == current_user.id)
        )
        user_config = result.scalar_one_or_none()

        if not user_config or not user_config.other_config:
            raise HTTPException(status_code=404, detail="not foundSSHkey")

        # Parse configuration
        other_config = json.loads(user_config.other_config)

        # DeleteSSHkey
        if 'sshPrivateKey' in other_config:
            del other_config['sshPrivateKey']
        if 'sshPublicKey' in other_config:
            del other_config['sshPublicKey']

        # Update configuration
        user_config.other_config = json.dumps(other_config)
        await db.commit()

        return {"message": "SSHKey deleted"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete SSH key for user {current_user.id}: {e}")
        raise HTTPException(status_code=500, detail="DeleteSSHKey failed, please try again later")


@router.post("/test", response_model=SSHKeyTestResponse)
async def test_ssh_key(
    *,
    db: AsyncSession = Depends(get_db),
    test_request: SSHKeyTestRequest,
) -> Any:
    current_user = deps.get_current_user()
    """
    testSSHIs the key valid?

    Args:
        test_request: containsrepo_urltest request
    """
    try:
        # Get user configuration
        result = await db.execute(
            select(UserConfig).where(UserConfig.user_id == current_user.id)
        )
        user_config = result.scalar_one_or_none()

        if not user_config or not user_config.other_config:
            raise HTTPException(status_code=404, detail="not foundSSHKey, please generate it firstSSHkey")

        # Parse configuration
        other_config = json.loads(user_config.other_config)

        if 'sshPrivateKey' not in other_config:
            raise HTTPException(status_code=404, detail="not foundSSHKey, please generate it firstSSHkey")

        # Decrypt private key
        private_key = decrypt_sensitive_data(other_config['sshPrivateKey'])
        public_key = other_config.get('sshPublicKey', '')

        # Verify that the key pair matches
        is_valid = SSHKeyService.verify_key_pair(private_key, public_key)
        logger.debug(f"Key pair validation result: {is_valid}")

        if not is_valid:
            return {
                "success": False,
                "message": "Key pair verification failed: private and public keys do not match",
                "output": "Please regenerateSSHkey"
            }

        # testSSHconnect
        result = GitSSHOperations.test_ssh_key(test_request.repo_url, private_key)

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to test SSH key for user {current_user.id}: {e}")
        raise HTTPException(status_code=500, detail="testSSHKey failed, please try again later")


@router.delete("/known-hosts")
async def clear_known_hosts_file(
) -> Any:
    current_user = deps.get_current_user()
    """
    clean upknown_hostsFile

    ClearSSH known_hostsAll host keys saved in the file.
    New ones will be accepted and saved the next time you connect.host key.
    """
    try:
        success = clear_known_hosts()

        if success:
            return {
                "success": True,
                "message": "known_hostsThe file has been cleaned and the host key will be re-saved the next time you connect"
            }
        else:
            raise HTTPException(status_code=500, detail="clean upknown_hostsFile failed")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to clear known_hosts for user {current_user.id}: {e}")
        raise HTTPException(status_code=500, detail="Cleanup failed, please try again later")
