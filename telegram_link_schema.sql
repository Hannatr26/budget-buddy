-- Run once as the Supabase project database owner in SQL Editor.
BEGIN;
CREATE TABLE budget_buddy.telegram_links (
    user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE
        DEFAULT nullif(current_setting('budget_buddy.user_id', true), '')::uuid,
    token_hash text UNIQUE,
    confirmation_hash text,
    telegram_id bigint CHECK (telegram_id > 0),
    expires_at timestamptz NOT NULL,
    confirmed_at timestamptz,
    CHECK (confirmed_at IS NULL OR (telegram_id IS NOT NULL AND token_hash IS NULL AND confirmation_hash IS NULL))
);
CREATE UNIQUE INDEX telegram_confirmed_identity_unique ON budget_buddy.telegram_links (telegram_id) WHERE confirmed_at IS NOT NULL;
ALTER TABLE budget_buddy.telegram_links ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_telegram_link ON budget_buddy.telegram_links FOR ALL TO budget_buddy_app
USING (user_id = nullif(current_setting('budget_buddy.user_id', true), '')::uuid)
WITH CHECK (user_id = nullif(current_setting('budget_buddy.user_id', true), '')::uuid);
REVOKE ALL ON budget_buddy.telegram_links FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON budget_buddy.telegram_links TO budget_buddy_app;
CREATE FUNCTION budget_buddy.claim_telegram_link(p_hash text, p_id bigint, p_confirmation text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF p_id IS NULL OR p_id <= 0 OR p_hash IS NULL OR p_hash !~ '^[0-9a-f]{64}$' OR p_confirmation IS NULL OR p_confirmation !~ '^[0-9a-f]{64}$' THEN RETURN false; END IF;
    IF EXISTS (SELECT 1 FROM budget_buddy.telegram_links WHERE telegram_id=p_id AND confirmed_at IS NOT NULL) THEN RETURN false; END IF;
    UPDATE budget_buddy.telegram_links SET telegram_id=p_id, token_hash=NULL, confirmation_hash=p_confirmation
    WHERE token_hash=p_hash AND expires_at > clock_timestamp() AND confirmed_at IS NULL AND telegram_id IS NULL;
    RETURN FOUND;
END $$;
CREATE FUNCTION budget_buddy.telegram_is_linked(p_id bigint)
RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT EXISTS (SELECT 1 FROM budget_buddy.telegram_links WHERE telegram_id=p_id AND confirmed_at IS NOT NULL);
$$;
REVOKE ALL ON FUNCTION budget_buddy.claim_telegram_link(text,bigint,text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION budget_buddy.telegram_is_linked(bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION budget_buddy.claim_telegram_link(text,bigint,text) TO budget_buddy_app;
GRANT EXECUTE ON FUNCTION budget_buddy.telegram_is_linked(bigint) TO budget_buddy_app;
COMMIT;
