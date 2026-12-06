-- Execute only through migrate_multiuser.py in a transaction.
LOCK TABLE budget_buddy.income, budget_buddy.categories, budget_buddy.transactions IN ACCESS EXCLUSIVE MODE;
DO $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM auth.users WHERE id = current_setting('budget_buddy.migration_owner')::uuid AND email_confirmed_at IS NOT NULL) THEN
   RAISE EXCEPTION 'Confirmed owner not found';
 END IF;
 IF (SELECT count(*) FROM budget_buddy.income) <> 1 OR
    (SELECT count(*) FROM budget_buddy.categories) <> 14 OR
    (SELECT count(*) FROM budget_buddy.transactions) <> 13 THEN
   RAISE EXCEPTION 'Existing counts changed; inspect before migrating';
 END IF;
END $$;
CREATE ROLE budget_buddy_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
ALTER TABLE budget_buddy.income ADD COLUMN user_id uuid REFERENCES auth.users(id);
ALTER TABLE budget_buddy.categories ADD COLUMN user_id uuid REFERENCES auth.users(id);
ALTER TABLE budget_buddy.transactions ADD COLUMN user_id uuid REFERENCES auth.users(id);
UPDATE budget_buddy.income SET user_id = current_setting('budget_buddy.migration_owner')::uuid;
UPDATE budget_buddy.categories SET user_id = current_setting('budget_buddy.migration_owner')::uuid;
UPDATE budget_buddy.transactions SET user_id = current_setting('budget_buddy.migration_owner')::uuid;
ALTER TABLE budget_buddy.income ALTER COLUMN user_id SET NOT NULL, ALTER COLUMN user_id SET DEFAULT nullif(current_setting('budget_buddy.user_id', true),'')::uuid;
ALTER TABLE budget_buddy.categories ALTER COLUMN user_id SET NOT NULL, ALTER COLUMN user_id SET DEFAULT nullif(current_setting('budget_buddy.user_id', true),'')::uuid;
ALTER TABLE budget_buddy.transactions ALTER COLUMN user_id SET NOT NULL, ALTER COLUMN user_id SET DEFAULT nullif(current_setting('budget_buddy.user_id', true),'')::uuid;
ALTER TABLE budget_buddy.income DROP CONSTRAINT income_pkey;
ALTER TABLE budget_buddy.income DROP CONSTRAINT income_id_check;
ALTER TABLE budget_buddy.income ADD PRIMARY KEY (id);
ALTER TABLE budget_buddy.income ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (START WITH 2);
ALTER TABLE budget_buddy.income ADD COLUMN source text NOT NULL DEFAULT 'Opening Income Balance';
ALTER TABLE budget_buddy.income ADD COLUMN received_on date;
ALTER TABLE budget_buddy.income ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE budget_buddy.income ADD CONSTRAINT income_source_check CHECK (length(trim(source)) BETWEEN 1 AND 120);
CREATE INDEX income_owner_idx ON budget_buddy.income(user_id, id);
DROP INDEX budget_buddy.category_name_group_unique;
CREATE UNIQUE INDEX category_name_group_unique ON budget_buddy.categories (user_id, lower(name), group_name);
ALTER TABLE budget_buddy.categories ADD CONSTRAINT category_owner_unique UNIQUE (user_id,id);
ALTER TABLE budget_buddy.transactions DROP CONSTRAINT transactions_category_id_fkey;
ALTER TABLE budget_buddy.transactions ADD CONSTRAINT transaction_category_owner_fkey FOREIGN KEY (user_id,category_id) REFERENCES budget_buddy.categories(user_id,id);
CREATE INDEX transaction_owner_idx ON budget_buddy.transactions(user_id,id);
REVOKE ALL ON SCHEMA budget_buddy FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL TABLES IN SCHEMA budget_buddy FROM PUBLIC, anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA budget_buddy FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA budget_buddy TO budget_buddy_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON budget_buddy.income TO budget_buddy_app;
GRANT SELECT, INSERT, UPDATE ON budget_buddy.categories TO budget_buddy_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON budget_buddy.transactions TO budget_buddy_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA budget_buddy TO budget_buddy_app;
ALTER TABLE budget_buddy.income ENABLE ROW LEVEL SECURITY;
ALTER TABLE budget_buddy.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE budget_buddy.transactions ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_income ON budget_buddy.income FOR ALL TO budget_buddy_app USING (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid) WITH CHECK (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid);
CREATE POLICY own_categories ON budget_buddy.categories FOR ALL TO budget_buddy_app USING (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid) WITH CHECK (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid);
CREATE POLICY own_transactions ON budget_buddy.transactions FOR ALL TO budget_buddy_app USING (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid) WITH CHECK (user_id = nullif(current_setting('budget_buddy.user_id',true),'')::uuid);
