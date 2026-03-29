"""
Business logic vulnerability knowledge module
"""

from ..base import KnowledgeDocument, KnowledgeCategory

BUSINESS_LOGIC = KnowledgeDocument(
    id="vuln_business_logic",
    title="Business logic vulnerability",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["business-logic", "logic-flaw", "workflow", "abuse"],
    content="""
# Business logic vulnerability

## Overview

Business logic vulnerabilities are flaws in an application's design or implementation that allow an attacker to manipulate legitimate functionality for malicious purposes. These types of vulnerabilities often cannot be detected by automated tools.

## vulnerability mode

### 1. price manipulation
```python
# danger mode - Client passes price
@app.route('/checkout', methods=['POST'])
def checkout():
    price = request.form['price']  # Get price from client
    process_payment(price)
```

### 2. Missing quantity verification
```python
# danger mode - Negative numbers not verified
def apply_discount(cart):
    quantity = int(request.form['quantity'])
    # Negative numbers not checked, may result in chargeback
    total = item_price * quantity  
```

### 3. process skip
```python
# danger mode - Verification steps can be skipped
@app.route('/step3')
def step3():
    # Not verified as completedstep1andstep2
    complete_order()
```

### 4. Race condition abuse
```python
# danger mode - Coupon usage without concurrency control
def use_coupon(user_id, coupon_code):
    coupon = get_coupon(coupon_code)
    if coupon.remaining > 0:
        apply_coupon(user_id)
        coupon.remaining -= 1  # race condition
```

### 5. Privilege escalation
```python
# danger mode - Role check can be bypassed
def update_user_role(target_user):
    new_role = request.form['role']
    # Only user login is verified, permissions are not verified
    target_user.role = new_role
```

## discovery technology

1. Understand business processes and rules
2. Analyze state transition diagrams
3. Check the validation of multi-step processes
4. Find price/Validation of key fields such as quantity
5. Analyze offers/discount logic
6. Check the handling of concurrent operations

## Common test scenarios

### E-commerce scene
- Modify order amount
- Negative item quantity
- Reuse coupons
- Skip payment verification

### financial scene
- Transfer amount manipulation
- double payment
- Balance race condition
- Currency rounding abuse

### Authentication scenario
- Password reset process abuse
- Account takeover
- Privilege escalation
- session pinning

## Repair suggestions

```python
# safe mode - Server price calculation
def checkout():
    cart = get_user_cart()
    price = calculate_price_server_side(cart)  # Server side computing
    process_payment(price)

# safe mode - Quantity verification
def apply_discount(cart):
    quantity = int(request.form['quantity'])
    if quantity <= 0 or quantity > MAX_QUANTITY:
        raise ValidationError("Invalid quantity")

# safe mode - Process status verification
def step3():
    if not session.get('step1_completed') or not session.get('step2_completed'):
        return redirect('/step1')

# safe mode - Concurrency control
def use_coupon(user_id, coupon_code):
    with db.transaction():
        coupon = Coupon.query.with_for_update().get(coupon_code)
        if coupon.remaining > 0:
            apply_coupon(user_id)
            coupon.remaining -= 1
            db.commit()
```

## Severity assessment

- Causing financial losses:Critical
- Bypassing key business rules:High
- Impact on data integrity:Medium
- User experience issues only:Low
""",
)

RATE_LIMITING = KnowledgeDocument(
    id="vuln_rate_limiting",
    title="Rate limit missing",
    category=KnowledgeCategory.VULNERABILITY,
    tags=["rate-limiting", "brute-force", "dos", "enumeration"],
    content="""
# Rate limit missing

## Overview

The lack of rate limiting allows attackers to make unlimited calls to sensitive endpoints, leading to brute force attacks, resource exhaustion, or information enumeration.

## vulnerability mode

### 1. No login restrictions
```python
# danger mode - Unlimited login retries
@app.route('/login', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']
    if authenticate(username, password):
        return create_session()
    return "failed"  # Can be retried infinitely
```

### 2. APINo frequency limit
```python
# danger mode - APIUnlimited calls
@app.route('/api/search')
def search():
    # Resource intensive operation, no rate limiting
    return expensive_search(request.args['q'])
```

### 3. SMS/Unlimited email sending
```python
# danger mode - Send function can be abused
@app.route('/send-code', methods=['POST'])
def send_code():
    phone = request.form['phone']
    send_sms(phone, generate_code())  # No frequency limit
```

## Repair suggestions

```python
from flask_limiter import Limiter

limiter = Limiter(app, key_func=get_remote_address)

# Login restrictions
@app.route('/login', methods=['POST'])
@limiter.limit("5 per minute")
def login():
    pass

# APILimit
@app.route('/api/search')
@limiter.limit("100 per hour")
def search():
    pass

# User-based restrictions
@app.route('/send-code', methods=['POST'])
@limiter.limit("3 per 10 minutes", key_func=lambda: request.form['phone'])
def send_code():
    pass
```

## Severity assessment

- Login/Unlimited password resets:High
- sensitiveAPIUnlimited:Medium
- AverageAPIUnlimited:Low
""",
)

__all__ = ["BUSINESS_LOGIC", "RATE_LIMITING"]
