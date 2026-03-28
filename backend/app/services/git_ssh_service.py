"""
Git SSHservice - generateSSHkey and useSSHway to accessGitwarehouse
"""

import os
import sys
import re
import shlex
import logging
import tempfile
import subprocess
import shutil
import hashlib
import base64
from typing import Tuple, Optional, Dict, List
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from cryptography.hazmat.backends import default_backend

# Configuration log
logger = logging.getLogger(__name__)


def is_valid_branch_name(branch: str) -> bool:
    """
    Verify Git Is the branch name legal?

    Git Branch name rules:
    - cannot be . or - Beginning
    - cannot contain .., ~, ^, :, ?, *, [, \\, space
    - cannot be / ending
    - cannot be .lock ending

    Args:
        branch: branch name

    Returns:
        Is it a legal branch name?
    """
    if not branch:
        return False

    # Basic format checking: only letters, numbers,-,_,/,.
    if not re.match(r'^[\w\-/.]+$', branch):
        return False

    # cannot be . or - Beginning
    if branch.startswith('.') or branch.startswith('-'):
        return False

    # cannot be / ending
    if branch.endswith('/'):
        return False

    # cannot be .lock ending
    if branch.endswith('.lock'):
        return False

    # cannot contain consecutive ..
    if '..' in branch:
        return False

    # cannot contain consecutive //
    if '//' in branch:
        return False

    return True


def get_ssh_config_dir() -> str:
    """
    getSSHConfigure directory path, create it if it does not exist

    Returns:
        SSHAbsolute path to the configuration directory
    """
    from app.core.config import settings

    ssh_config_path = Path(settings.SSH_CONFIG_PATH)

    # Make sure the directory exists
    ssh_config_path.mkdir(parents=True, exist_ok=True)

    # Set directory permissions (accessible only to owner)
    if sys.platform != 'win32':
        os.chmod(ssh_config_path, 0o700)

    return str(ssh_config_path.absolute())


def get_known_hosts_file() -> str:
    """
    getknown_hostsFile path, created if it does not exist

    Returns:
        known_hostsabsolute path to file
    """
    ssh_config_dir = get_ssh_config_dir()
    known_hosts_file = Path(ssh_config_dir) / 'known_hosts'

    # Create the file if it does not exist
    if not known_hosts_file.exists():
        known_hosts_file.touch()
        # Set file permissions
        if sys.platform != 'win32':
            os.chmod(known_hosts_file, 0o600)

    return str(known_hosts_file.absolute())


def clear_known_hosts() -> bool:
    """
    clean upknown_hostsFile content

    Returns:
        Is the cleanup successful?
    """
    try:
        known_hosts_file = get_known_hosts_file()
        # Clear file contents
        with open(known_hosts_file, 'w') as f:
            f.write('')
        logger.info(f"Cleared known_hosts file: {known_hosts_file}")
        return True
    except Exception as e:
        logger.error(f"Failed to clear known_hosts: {e}")
        return False


def set_secure_file_permissions(file_path: str):
    """
    Set security permissions for files (Unix: 0600, Windows: Only the current user can read and write)

    Args:
        file_path: file path
    """
    if sys.platform == 'win32':
        # WindowsSystem usageicaclsCommand to set permissions
        try:
            # Remove all inherited permissions
            subprocess.run(
                ['icacls', file_path, '/inheritance:r'],
                capture_output=True,
                check=True
            )
            # Give only the current user full control permissions
            subprocess.run(
                ['icacls', file_path, '/grant:r', f'{os.environ.get("USERNAME")}:(F)'],
                capture_output=True,
                check=True
            )
        except Exception as e:
            logger.warning(f"Failed to set Windows file permissions: {e}")
            # Try usingos.chmodas a backup plan
            try:
                os.chmod(file_path, 0o600)
            except:
                pass
    else:
        # Unix/Linux/Macsystem
        os.chmod(file_path, 0o600)


class SSHKeyService:
    """SSHkey service"""

    @staticmethod
    def get_public_key_fingerprint(public_key: str) -> Optional[str]:
        """
        CalculateSSHpublic keySHA256fingerprint

        Args:
            public_key: SSHpublic key (OpenSSHformat)

        Returns:
            SHA256Fingerprint string, in the format of: SHA256:Js1ypfoB+N2IfrCGgSj81vHnK4F/XxUV6Y9KUwKoFx8
        """
        try:
            # Parse public key (Try a smaller scope of operations: ssh-ed25519 AAAAC3Nza...)
            parts = public_key.strip().split()
            if len(parts) < 2:
                return None

            # getbase64Encoded public key data
            key_data = parts[1]

            # Decodebase64
            key_bytes = base64.b64decode(key_data)

            # CalculateSHA256Hash
            sha256_hash = hashlib.sha256(key_bytes).digest()

            # Convert tobase64(no padding)
            fingerprint = base64.b64encode(sha256_hash).decode('utf-8').rstrip('=')

            return f"SHA256:{fingerprint}"

        except Exception as e:
            logger.error(f"Fingerprint calculation error: {e}")
            return None

    @staticmethod
    def verify_key_pair(private_key: str, public_key: str) -> bool:
        """
        Verify that private and public keys match

        Args:
            private_key: SSHPrivate key (supports traditionalRSA PEMformat orOpenSSHformat)
            public_key: SSHpublic key (OpenSSHformat)

        Returns:
            Does it match
        """
        try:
            from cryptography.hazmat.primitives.serialization import (
                load_ssh_private_key,
                load_pem_private_key
            )
            from cryptography.hazmat.backends import default_backend

            # Try loading the private key (multiple formats supported)
            private_key_bytes = private_key.encode('utf-8')
            private_key_obj = None

            # First try asOpenSSHformat loading
            try:
                private_key_obj = load_ssh_private_key(
                    private_key_bytes,
                    password=None,
                    backend=default_backend()
                )
            except Exception:
                # If that fails, try as traditionalPEMFormat loading (supportsRSA,DSA,ECetc.)
                try:
                    private_key_obj = load_pem_private_key(
                        private_key_bytes,
                        password=None,
                        backend=default_backend()
                    )
                except Exception as e:
                    logger.debug(f"Failed to load private key: {e}")
                    return False

            if not private_key_obj:
                return False

            # Derive public key from private key
            derived_public_key = private_key_obj.public_key()
            derived_public_bytes = derived_public_key.public_bytes(
                encoding=serialization.Encoding.OpenSSH,
                format=serialization.PublicFormat.OpenSSH
            ).decode('utf-8').strip()

            # Compare (remove possible comment parts)
            expected_public = public_key.split()[0] + ' ' + public_key.split()[1]
            actual_public = derived_public_bytes.split()[0] + ' ' + derived_public_bytes.split()[1]

            return expected_public == actual_public

        except Exception as e:
            logger.error(f"Key verification error: {e}")
            return False

    @staticmethod
    def generate_rsa_key(key_size: int = 4096) -> Tuple[str, str]:
        """
        generateRSA SSHkey pair

        Args:
            key_size: RSAKey size (bits), default4096

        Returns:
            (private_key, public_key): Tuple of private and public keys, private key using traditionalPEMTry a smaller scope of operations
        """
        # generateRSAprivate key
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=key_size,
            backend=default_backend()
        )

        # Serialize private key to legacyPEMformat(BEGIN RSA PRIVATE KEY, better compatibility)
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption()
        ).decode('utf-8')

        # Get the public key and serialize toOpenSSHTry a smaller scope of operations
        public_key = private_key.public_key()
        public_openssh = public_key.public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH
        ).decode('utf-8')

        return private_pem, public_openssh

    @staticmethod
    def generate_ed25519_key() -> Tuple[str, str]:
        """
        generateED25519 SSHKey pair (alternative method, used by defaultRSA)

        Returns:
            (private_key, public_key): A tuple of private and public keys, bothOpenSSHTry a smaller scope of operations
        """
        # generateED25519private key
        private_key = ed25519.Ed25519PrivateKey.generate()

        # The serialized private key isOpenSSHTry a smaller scope of operations
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption()
        ).decode('utf-8')

        # Get the public key and serialize toOpenSSHTry a smaller scope of operations
        public_key = private_key.public_key()
        public_openssh = public_key.public_bytes(
            encoding=serialization.Encoding.OpenSSH,
            format=serialization.PublicFormat.OpenSSH
        ).decode('utf-8')

        return private_pem, public_openssh


class GitSSHOperations:
    """Git SSHOperation class - UseSSHKey cloning and pulling repository"""

    @staticmethod
    def is_ssh_url(url: str) -> bool:
        """
        judgeURLIs itSSHTry a smaller scope of operations

        Args:
            url: GitwarehouseURL

        Returns:
            Is itSSH URL
        """
        return url.startswith('git@') or url.startswith('ssh://')

    @staticmethod
    def clone_repo_with_ssh(repo_url: str, private_key: str, target_dir: str, branch: str = None) -> Dict[str, any]:
        """
        UseSSHKey cloningGitwarehouse

        Args:
            repo_url: SSHFormattedGit URL (For example: git@github.com:user/repo.git)
            private_key: SSHPrivate key content
            target_dir: target directory
            branch: branch name

        Returns:
            Operation result dictionary
        """
        from app.core.config import settings

        temp_dir = None
        try:
            # Verify branch name (if provided)
            if branch and not is_valid_branch_name(branch):
                logger.warning(f"Invalid branch name rejected: {branch}")
                return {'success': False, 'message': f'Invalid branch name: {branch}'}

            # Create a temporary directory for storageSSHkey
            temp_dir = tempfile.mkdtemp(prefix='deepaudit_ssh_')
            key_file = os.path.join(temp_dir, 'id_rsa')

            # Write private key
            with open(key_file, 'w') as f:
                f.write(private_key)
            set_secure_file_permissions(key_file)

            # Use persistentknown_hostsFile
            known_hosts_file = get_known_hosts_file()

            # settingsGit SSHcommand, just useBlueWhalegeneratedSSHkey
            env = os.environ.copy()

            # buildSSHcommand (using shlex.quote Escape paths to prevent command injection)
            ssh_cmd = (
                f"ssh -i {shlex.quote(key_file)} "
                f"-o StrictHostKeyChecking=accept-new "
                f"-o UserKnownHostsFile={shlex.quote(known_hosts_file)} "
                f"-o PreferredAuthentications=publickey "
                f"-o IdentitiesOnly=yes"
            )

            env['GIT_SSH_COMMAND'] = ssh_cmd
            logger.debug(f"Using SSH key file: {key_file}")
            logger.debug(f"Using known_hosts file: {known_hosts_file}")

            # executegit clone
            cmd = ['git', 'clone', '--depth', '1']
            if branch:  # Only added if branch is explicitly specified
                cmd.extend(['--branch', branch])
            cmd.extend([repo_url, target_dir])

            result = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=settings.SSH_CLONE_TIMEOUT
            )

            if result.returncode == 0:
                return {
                    'success': True,
                    'message': 'Warehouse cloned successfully',
                    'path': target_dir
                }
            else:
                logger.error(f"Git clone failed: {result.stderr}")
                return {
                    'success': False,
                    'message': 'Repository cloning failed',
                    'error': result.stderr
                }

        except subprocess.TimeoutExpired:
            logger.error(f"Git clone timeout after {settings.SSH_CLONE_TIMEOUT}s")
            return {'success': False, 'message': f'Clone timeout (exceeded{settings.SSH_CLONE_TIMEOUT}seconds)'}
        except Exception as e:
            logger.error(f"Git clone error: {e}")
            return {'success': False, 'message': f'Cloning failed: {str(e)}'}
        finally:
            # Clean temporary files
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    @staticmethod
    def get_repo_files_via_ssh(repo_url: str, private_key: str, branch: str = "main",
                                exclude_patterns: List[str] = None) -> List[Dict[str, str]]:
        """
        PassSSHClone the repository and get the file list

        Args:
            repo_url: SSHFormattedGit URL
            private_key: SSHprivate key
            branch: branch name
            exclude_patterns: exclude pattern list

        Returns:
            List of files, each file containspathand content
        """
        temp_clone_dir = None
        try:
            # Create temporary clone directory
            temp_clone_dir = tempfile.mkdtemp(prefix='deepaudit_clone_')

            # Clone repository
            clone_result = GitSSHOperations.clone_repo_with_ssh(
                repo_url, private_key, temp_clone_dir, branch
            )

            if not clone_result['success']:
                raise Exception(f"Failed to clone repository: {clone_result.get('error', '')}")

            # Scan a directory for a list of files
            from app.services.scanner import is_text_file, should_exclude

            files = []
            for root, dirs, filenames in os.walk(temp_clone_dir):
                # exclude.gitDirectory
                if '.git' in dirs:
                    dirs.remove('.git')

                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    # Get relative path
                    rel_path = os.path.relpath(file_path, temp_clone_dir)

                    # Check if it should be excluded
                    if should_exclude(rel_path, exclude_patterns):
                        continue

                    # Only process text files
                    if not is_text_file(rel_path):
                        continue

                    try:
                        # Read file contents
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()

                        files.append({
                            'path': rel_path.replace('\\', '/'),  # Use uniformly/as path separator
                            'content': content
                        })
                    except Exception as e:
                        logger.debug(f"read file {rel_path} failed: {e}")
                        continue

            return files

        except Exception as e:
            logger.error(f"getSSHWarehouse file failed: {e}")
            raise
        finally:
            # Clean temporary clone directory
            if temp_clone_dir and os.path.exists(temp_clone_dir):
                shutil.rmtree(temp_clone_dir, ignore_errors=True)

    @staticmethod
    def test_ssh_key(repo_url: str, private_key: str) -> Dict[str, any]:
        """
        testSSHIs the key valid?

        Args:
            repo_url: SSHFormattedGit URL
            private_key: SSHprivate key

        Returns:
            Test result dictionary
        """
        from app.core.config import settings

        temp_dir = None
        try:
            # fromURLExtract host
            if '@' in repo_url:
                host_part = repo_url.split('@')[1].split(':')[0]
            else:
                return {'success': False, 'message': 'URLInvalid format'}

            # Verify hostname format (prevent injection)
            if not re.match(r'^[\w\-\.]+$', host_part):
                logger.warning(f"Invalid host name rejected: {host_part}")
                return {'success': False, 'message': 'Invalid hostname'}

            # Create a temporary directory to store the key
            temp_dir = tempfile.mkdtemp(prefix='deepaudit_ssh_test_')
            key_file = os.path.join(temp_dir, 'id_rsa')

            # Write private key
            with open(key_file, 'w') as f:
                f.write(private_key)

            # Verify that the file was created
            if not os.path.exists(key_file):
                return {'success': False, 'message': 'Private key file creation failed'}

            set_secure_file_permissions(key_file)

            # Use persistentknown_hostsFile
            known_hosts_file = get_known_hosts_file()

            # buildSSHcommand (use list form to avoidshellinjection)
            cmd = [
                'ssh',
                '-i', key_file,
                '-o', 'StrictHostKeyChecking=accept-new',
                '-o', f'UserKnownHostsFile={known_hosts_file}',
                '-o', f'ConnectTimeout={settings.SSH_CONNECT_TIMEOUT}',
                '-o', 'PreferredAuthentications=publickey',
                '-o', 'IdentitiesOnly=yes',
                '-v',
                '-T', f'git@{host_part}'
            ]

            logger.debug(f"Testing SSH connection to: {host_part}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.SSH_TEST_TIMEOUT
            )

            # GitHub/GitLab/CodeUpofSSHThe test usually returns a non-0status code, but will show authentication success in the output
            output = result.stdout + result.stderr
            output_lower = output.lower()

            # special inspectionAnonymous(Indicates that the public key is not added or associated with the user account)
            if 'anonymous' in output_lower:
                return {
                    'success': True,
                    'message': 'SSHThe connection is successful, but the public key is not associated with the user account',
                    'output': 'Tip: Server DisplayAnonymous,This is normal behavior when using deployment keys.\npleaseGitAdded in service settingsSSHpublic key.'
                }

            # Check if authentication is successful
            success_indicators = [
                ('successfully authenticated', True),
                ('hi ', True),
                ('welcome to gitlab', '@' in output),
                ('welcome to codeup', '@' in output),
            ]

            is_success = False
            for indicator, extra_check in success_indicators:
                if indicator in output_lower:
                    if extra_check is True or extra_check:
                        is_success = True
                        break

            if is_success:
                return {
                    'success': True,
                    'message': 'SSHKey verification successful',
                    'output': output
                }
            else:
                # Provide more detailed error information
                error_msg = 'SSHCheck whether the network connection is normal'
                if 'permission denied' in output_lower:
                    error_msg = 'SSHKey verification failed: Permission denied, please confirm that the public key has been added toGitservice'
                elif 'connection refused' in output_lower:
                    error_msg = 'SSHConnection refused, please check network connection'
                elif 'no route to host' in output_lower:
                    error_msg = 'SSHConnection failed: Unable to connect to host'
                elif not output.strip():
                    error_msg = 'SSHConnection failed: No response received'

                return {
                    'success': False,
                    'message': error_msg,
                    'output': output if output.strip() else 'No response received'
                }

        except subprocess.TimeoutExpired:
            logger.warning(f"SSH test timeout after {settings.SSH_TEST_TIMEOUT}s")
            return {
                'success': False,
                'message': f'SSHConnection timeout ({settings.SSH_TEST_TIMEOUT}seconds)',
                'output': 'Connection timed out, please check the network orGitService availability'
            }
        except Exception as e:
            logger.error(f"SSH test error: {e}")
            return {
                'success': False,
                'message': 'Test failed, please try again later',
                'output': ''
            }
        finally:
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
