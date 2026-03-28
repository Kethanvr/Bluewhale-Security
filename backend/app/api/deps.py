from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db

class MockUser:
    id = "11111111-1111-1111-1111-111111111111"
    is_superuser = True
    email = "demo@example.com"
    is_active = True
    role = "admin"

def get_current_user():
    return MockUser()

def get_current_active_superuser():
    return MockUser()
