"""
Sensitive information encryption service
Use Fernet Symmetric encryption algorithm encryption API Key sensitive information
"""

import base64
import hashlib
from typing import Optional
from cryptography.fernet import Fernet
from app.core.config import settings


class EncryptionService:
    """Encryption service - Used to encrypt and decrypt sensitive information"""
    
    _instance: Optional['EncryptionService'] = None
    _fernet: Optional[Fernet] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_fernet()
        return cls._instance
    
    def _init_fernet(self):
        """initialization Fernet Encryptor, use SECRET_KEY derived key"""
        # Use SHA256 Hash SECRET_KEY generate 32 Byte key
        key_bytes = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
        # Fernet need base64 coded 32 Byte key
        fernet_key = base64.urlsafe_b64encode(key_bytes)
        self._fernet = Fernet(fernet_key)
    
    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt plain text string
        
        Args:
            plaintext: plaintext to be encrypted
            
        Returns:
            Encrypted ciphertext (base64encoding)
        """
        if not plaintext:
            return ""
        
        encrypted = self._fernet.encrypt(plaintext.encode('utf-8'))
        return encrypted.decode('utf-8')
    
    def decrypt(self, ciphertext: str) -> str:
        """
        Decrypt ciphertext string
        
        Args:
            ciphertext: The ciphertext to be decrypted (base64encoding)
            
        Returns:
            Decrypted plaintext
        """
        if not ciphertext:
            return ""
        
        try:
            decrypted = self._fernet.decrypt(ciphertext.encode('utf-8'))
            return decrypted.decode('utf-8')
        except Exception:
            # If decryption fails, it may be old unencrypted data and the original value will be returned directly.
            return ciphertext
    
    def is_encrypted(self, value: str) -> bool:
        """
        Check if value is encrypted
        
        Args:
            value: value to check
            
        Returns:
            Is it encrypted?
        """
        if not value:
            return False
        
        try:
            # Try to decrypt, if successful it means it is encrypted
            self._fernet.decrypt(value.encode('utf-8'))
            return True
        except Exception:
            return False


# Global encryption service instance
encryption_service = EncryptionService()


def encrypt_sensitive_data(data: str) -> str:
    """Convenience functions for encrypting sensitive data"""
    return encryption_service.encrypt(data)


def decrypt_sensitive_data(data: str) -> str:
    """Convenience functions for decrypting sensitive data"""
    return encryption_service.decrypt(data)
