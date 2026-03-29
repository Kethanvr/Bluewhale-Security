"""
Race condition vulnerability knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


RACE_CONDITION = KnowledgeDocument(
    id="vuln_race_condition",
    title="Race Condition",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["race", "condition", "toctou", "concurrency", "thread"],
    severity="medium",
    cwe_ids=["CWE-362", "CWE-367"],
    owasp_ids=["A04:2021"],
    content="""
Race conditions occur when there is a time window between multiple operations, and an attacker can use this window to change the state of the system.

## danger mode

### TOCTOU (Time-of-Check to Time-of-Use)
```python
# danger - There is a time window between inspection and use
if os.path.exists(filepath):  # Check
    # The attacker can replace the file at this point
    with open(filepath) as f:  # Use
        data = f.read()

# danger - Balance check
if user.balance >= amount:  # Check
    # Concurrent requests may pass the check at the same time
    user.balance -= amount  # Use
    db.commit()
```

### double payment/Withdraw cash
```python
# danger - Lock-free balance operations
@app.route('/withdraw', methods=['POST'])
def withdraw():
    amount = request.json['amount']
    if current_user.balance >= amount:
        current_user.balance -= amount
        db.commit()
        return transfer_money(amount)
```

### File operation race condition
```python
# danger - temporary files
import tempfile
fd, path = tempfile.mkstemp()
# An attacker could access or replace the file at this point
os.chmod(path, 0o644)
```

### session race
```python
# danger - session update
session['cart_total'] = calculate_total()
# Concurrent requests may override
apply_discount(session['cart_total'])
```

## Detection points
1. Check-usage mode (if exists then use)
2. balance/Numerical operations such as inventory
3. File creation and permission settings
4. Lock-free database operations
5. Session state modification

## safety practices
1. Using database transactions and locks
2. Atomic operations
3. Use file lock
4. optimistic locking/pessimistic lock
5. Idempotent design

## Fix example

### database lock
```python
# safe - UseSELECT FOR UPDATE
from sqlalchemy import select

@app.route('/withdraw', methods=['POST'])
def withdraw():
    amount = request.json['amount']
    
    with db.begin():
        # row level lock
        user = db.execute(
            select(User).where(User.id == current_user.id).with_for_update()
        ).scalar_one()
        
        if user.balance >= amount:
            user.balance -= amount
            return transfer_money(amount)
        else:
            return "Insufficient balance", 400
```

### Atomic operations
```python
# safe - Atomic updates
from sqlalchemy import update

result = db.execute(
    update(User)
    .where(User.id == user_id)
    .where(User.balance >= amount)  # condition update
    .values(balance=User.balance - amount)
)
if result.rowcount == 0:
    return "Insufficient balance", 400
```

### file lock
```python
# safe - Use file lock
import fcntl

with open(filepath, 'r+') as f:
    fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    try:
        data = f.read()
        # Process data
        f.seek(0)
        f.write(new_data)
    finally:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
```
""",
)
