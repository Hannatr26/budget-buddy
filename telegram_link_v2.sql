BEGIN;
ALTER TABLE budget_buddy.telegram_links
 ADD COLUMN IF NOT EXISTS request_id text,
 ADD COLUMN IF NOT EXISTS browser_hash text,
 ADD COLUMN IF NOT EXISTS approved_at timestamptz,
 ADD COLUMN IF NOT EXISTS telegram_name text,
 ADD COLUMN IF NOT EXISTS telegram_username text;
CREATE UNIQUE INDEX IF NOT EXISTS telegram_link_request_unique ON budget_buddy.telegram_links(request_id);
CREATE OR REPLACE FUNCTION budget_buddy.claim_telegram_link_v2(p_hash text,p_id bigint,p_name text,p_username text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE result text;
BEGIN
 IF p_id IS NULL OR p_id<=0 OR p_hash IS NULL OR p_hash !~ '^[0-9a-f]{64}$' THEN RETURN NULL; END IF;
 IF EXISTS (SELECT 1 FROM budget_buddy.telegram_links WHERE telegram_id=p_id AND confirmed_at IS NOT NULL) THEN RETURN NULL; END IF;
 UPDATE budget_buddy.telegram_links SET telegram_id=p_id,token_hash=NULL,telegram_name=left(p_name,128),telegram_username=left(p_username,32)
 WHERE token_hash=p_hash AND browser_hash IS NOT NULL AND expires_at>clock_timestamp() AND confirmed_at IS NULL AND telegram_id IS NULL
 RETURNING request_id INTO result;
 RETURN result;
END $$;
CREATE OR REPLACE FUNCTION budget_buddy.approve_telegram_link_v2(p_request text,p_id bigint,p_approve boolean)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF p_request IS NULL OR p_request !~ '^[0-9a-f]{32}$' OR p_id IS NULL OR p_id<=0 OR p_approve IS NULL THEN RETURN false; END IF;
 IF p_approve THEN
  UPDATE budget_buddy.telegram_links SET approved_at=clock_timestamp()
  WHERE request_id=p_request AND telegram_id=p_id AND browser_hash IS NOT NULL AND confirmed_at IS NULL AND approved_at IS NULL AND expires_at>clock_timestamp();
 ELSE
  DELETE FROM budget_buddy.telegram_links WHERE request_id=p_request AND telegram_id=p_id AND browser_hash IS NOT NULL AND confirmed_at IS NULL AND expires_at>clock_timestamp();
 END IF;
 RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION budget_buddy.claim_telegram_link_v2(text,bigint,text,text) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION budget_buddy.approve_telegram_link_v2(text,bigint,boolean) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION budget_buddy.claim_telegram_link_v2(text,bigint,text,text) TO budget_buddy_app;
GRANT EXECUTE ON FUNCTION budget_buddy.approve_telegram_link_v2(text,bigint,boolean) TO budget_buddy_app;
COMMIT;
