"""
Supabase Safety knowledge
"""

from ..base import KnowledgeDocument, KnowledgeCategory


SUPABASE_SECURITY = KnowledgeDocument(
    id="framework_supabase",
    title="Supabase Security",
    category=KnowledgeCategory.FRAMEWORK,
    tags=["supabase", "postgresql", "rls", "auth", "baas"],
    content="""
Supabase is an open sourceFirebasealternatives, security mainly relies onRow Level Security (RLS).

## core security mechanism
1. Row Level Security (RLS)
2. JWTCertification
3. PostgreSQLPermission system

## Common vulnerability patterns

### RLSNot enabled
```sql
-- danger - Table is not enabledRLS
CREATE TABLE posts (
    id SERIAL PRIMARY KEY,
    user_id UUID,
    content TEXT
);
-- All data is accessible to anyone!

-- safe - enableRLS
ALTER TABLE posts ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can only see their own posts"
ON posts FOR SELECT
USING (auth.uid() = user_id);
```

### RLSStrategy is incomplete
```sql
-- danger - onlySELECTStrategy
CREATE POLICY "select_policy" ON posts FOR SELECT
USING (auth.uid() = user_id);
-- INSERT/UPDATE/DELETEWithout a strategy, it can be bypassed

-- safe - completeCRUDStrategy
CREATE POLICY "insert_policy" ON posts FOR INSERT
WITH CHECK (auth.uid() = user_id);

CREATE POLICY "update_policy" ON posts FOR UPDATE
USING (auth.uid() = user_id);

CREATE POLICY "delete_policy" ON posts FOR DELETE
USING (auth.uid() = user_id);
```

### Server key leaked
```javascript
// danger - Used in front-endservice_rolekey
const supabase = createClient(url, 'service_role_key');
// service_rolebypassRLS!

// safe - The front end only usesanon key
const supabase = createClient(url, 'anon_key');
```

### unsafe function
```sql
-- danger - SECURITY DEFINERfunction
CREATE FUNCTION get_all_users()
RETURNS SETOF users
LANGUAGE sql
SECURITY DEFINER  -- Execute with function owner permissions
AS $$
    SELECT * FROM users;
$$;

-- safe - UseSECURITY INVOKERor add check
CREATE FUNCTION get_user_data(target_user_id UUID)
RETURNS SETOF users
LANGUAGE sql
SECURITY INVOKER
AS $$
    SELECT * FROM users WHERE id = target_user_id;
$$;
```

### Bucket permissions
```sql
-- danger - Public bucket
INSERT INTO storage.buckets (id, name, public)
VALUES ('uploads', 'uploads', true);
-- Anyone can access all files

-- safe - private bucket + RLS
INSERT INTO storage.buckets (id, name, public)
VALUES ('uploads', 'uploads', false);

CREATE POLICY "Users can access own files"
ON storage.objects FOR SELECT
USING (auth.uid()::text = (storage.foldername(name))[1]);
```

### JWTAuthentication bypass
```javascript
// danger - No verificationJWT
const { data } = await supabase
    .from('posts')
    .select('*')
    .eq('user_id', userIdFromRequest);  // Users can forge

// safe - Useauth.uid()
// RLSused in strategyauth.uid()automatically fromJWTGet userID
```

### Edge Functionssafe
```typescript
// danger - Does not verify request source
Deno.serve(async (req) => {
    const { userId } = await req.json();
    // Use directly the user-provideduserId
});

// safe - fromJWTGet user
import { createClient } from '@supabase/supabase-js';

Deno.serve(async (req) => {
    const authHeader = req.headers.get('Authorization');
    const supabase = createClient(url, anonKey, {
        global: { headers: { Authorization: authHeader } }
    });
    const { data: { user } } = await supabase.auth.getUser();
    // Use verifieduser.id
});
```

## Safety Checklist
1. All tables are enabledRLS
2. Each table has a completeCRUDStrategy
3. The front end only usesanon key
4. service_role keyOnly used on the server side
5. The bucket has an appropriate access policy
6. Function usageSECURITY INVOKER
7. Edge FunctionsVerifyJWT
""",
)
