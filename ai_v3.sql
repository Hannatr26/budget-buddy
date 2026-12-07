BEGIN;
CREATE TABLE IF NOT EXISTS budget_buddy.ai_receipts (
 user_id uuid NOT NULL DEFAULT current_setting('budget_buddy.user_id')::uuid REFERENCES auth.users(id) ON DELETE CASCADE,
 nonce text NOT NULL CHECK (nonce ~ '^[0-9a-f]{24}$'),
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(user_id,nonce)
);
ALTER TABLE budget_buddy.ai_receipts ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS own_receipts ON budget_buddy.ai_receipts;
CREATE POLICY own_receipts ON budget_buddy.ai_receipts FOR ALL TO budget_buddy_app USING (user_id=current_setting('budget_buddy.user_id',true)::uuid) WITH CHECK (user_id=current_setting('budget_buddy.user_id',true)::uuid);
REVOKE ALL ON budget_buddy.ai_receipts FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT ON budget_buddy.ai_receipts TO budget_buddy_app;
COMMIT;
