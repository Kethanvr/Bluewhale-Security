"""
FastAPI Correct verification
"""

from ..base import KnowledgeDocument, KnowledgeCategory


FASTAPI_SECURITY = KnowledgeDocument(
    id="framework_fastapi",
    title="FastAPI Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["fastapi", "python", "api", "async", "pydantic"],
    content="""
FastAPI is a modernPython WebThe framework has many security features built into it, but there are still some common issues to be aware of.

## security features
1. PydanticAutomatic data validation
2. Automatically generatedOpenAPIDocumentation
3. Built-inOAuth2/JWTsupport
4. dependency injection system

## Common vulnerability patterns

### SQLInject
```python
# danger - originalSQL
@app.get("/users")
async def get_users(name: str):
    query = f"SELECT * FROM users WHERE name = '{name}'"
    return await database.fetch_all(query)

# safe - Parameterized query
@app.get("/users")
async def get_users(name: str):
    query = "SELECT * FROM users WHERE name = :name"
    return await database.fetch_all(query, {"name": name})
```

### IDOR
```python
# danger - No permission check
@app.get("/users/{user_id}")
async def get_user(user_id: int):
    return await User.get(user_id)

# safe - Verify permissions
@app.get("/users/{user_id}")
async def get_user(user_id: int, current_user: User = Depends(get_current_user)):
    if user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403)
    return await User.get(user_id)
```

### path traversal
```python
# danger
@app.get("/files/{filename}")
async def get_file(filename: str):
    return FileResponse(f"/uploads/{filename}")

# safe - Verify path
@app.get("/files/{filename}")
async def get_file(filename: str):
    safe_path = Path("/uploads").resolve() / filename
    if not str(safe_path.resolve()).startswith(str(Path("/uploads").resolve())):
        raise HTTPException(status_code=400)
    return FileResponse(safe_path)
```

### JWTConfiguration issues
```python
# danger - weak key
SECRET_KEY = "secret"

# danger - Don't verify signature
jwt.decode(token, options={"verify_signature": False})

# safe
SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
```

### CORSConfiguration
```python
# danger - allow all sources
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,  # Dangerous combination!
)

# safe - Specify source
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://example.com"],
    allow_credentials=True,
)
```

## Safety Checklist
1. Do all endpoints have appropriate certifications?
2. Whether to useDependsPerform permission check
3. Whether file operations verify paths
4. SQLCheck whether the query is parameterized
5. CORSIs the configuration reasonable?
6. JWTAre keys stored securely?
7. Whether sensitive data is exposed in the response
""",
)
