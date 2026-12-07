"""Authenticated web linking routes. No financial operation is performed here."""
import hashlib
import os
import re
import secrets
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
import psycopg
import database_postgres as db

router = APIRouter(prefix='/telegram', tags=['Telegram'])


def digest(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def connection():
    return db.connect()


def check_rls(conn):
    if not conn.execute("SELECT row_security_active('budget_buddy.telegram_links'::regclass) AS active").fetchone()['active']:
        raise RuntimeError('Telegram link row security is not active')


@router.get('/status')
def status():
    with connection() as conn:
        check_rls(conn)
        row = conn.execute('SELECT telegram_id, confirmed_at, expires_at > now() AS valid, request_id, approved_at, telegram_name, telegram_username FROM telegram_links').fetchone()
    if not row:
        return {'state': 'unlinked'}
    if row['confirmed_at']:
        return {'state': 'linked', 'telegram_id': str(row['telegram_id'])}
    if not row['valid']:
        return {'state': 'expired'}
    return {'state': 'approved' if row['approved_at'] else 'claimed' if row['telegram_id'] else 'pending', 'telegram_id': str(row['telegram_id']) if row['telegram_id'] else None, 'request_id': row['request_id'], 'telegram_name': row['telegram_name'], 'telegram_username': row['telegram_username']}


@router.post('/link')
def issue():
    username = os.getenv('TELEGRAM_BOT_USERNAME', '').lstrip('@')
    if not re.fullmatch(r'[A-Za-z0-9_]{5,32}', username) or not username.lower().endswith('bot'):
        raise HTTPException(503, 'Telegram linking is not configured')
    token = secrets.token_urlsafe(32)
    with connection() as conn:
        check_rls(conn)
        row = conn.execute('''INSERT INTO telegram_links (token_hash, expires_at)
            VALUES (%s, now()+interval '5 minutes')
            ON CONFLICT (user_id) DO UPDATE SET token_hash=excluded.token_hash,
            expires_at=excluded.expires_at, telegram_id=NULL, confirmation_hash=NULL, request_id=NULL, browser_hash=NULL, approved_at=NULL, telegram_name=NULL, telegram_username=NULL
            WHERE telegram_links.confirmed_at IS NULL RETURNING user_id''', (digest(token),)).fetchone()
        if not row:
            raise HTTPException(409, 'Unlink your current Telegram account first')
    return {'url': f'https://t.me/{username}?start={token}', 'expires_in': 300}


class Confirmation(BaseModel):
    code: str = Field(pattern=r'^[0-9a-fA-F]{16}$')


@router.post('/confirm')
def confirm(data: Confirmation):
    try:
        with connection() as conn:
            check_rls(conn)
            row = conn.execute('''UPDATE telegram_links SET confirmed_at=now(), confirmation_hash=NULL, token_hash=NULL
                WHERE confirmed_at IS NULL AND telegram_id IS NOT NULL AND expires_at > now()
                AND confirmation_hash=%s RETURNING telegram_id''', (digest(data.code.lower()),)).fetchone()
            if not row:
                raise HTTPException(400, 'Invalid or expired confirmation code')
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, 'This Telegram account is already linked') from None
    return {'state': 'linked', 'telegram_id': str(row['telegram_id'])}


@router.delete('/link')
def unlink():
    with connection() as conn:
        check_rls(conn)
        conn.execute('DELETE FROM telegram_links')
    return {'state': 'unlinked'}


@router.post('/link-v2')
def issue_v2():
    username = os.getenv('TELEGRAM_BOT_USERNAME', '').lstrip('@')
    if not re.fullmatch(r'[A-Za-z0-9_]{5,32}', username) or not username.lower().endswith('bot'):
        raise HTTPException(503, 'Telegram linking is not configured')
    token = 'v2_' + secrets.token_urlsafe(32)
    browser_secret = secrets.token_urlsafe(32)
    request_id = secrets.token_hex(16)
    with connection() as conn:
        check_rls(conn)
        row = conn.execute("""INSERT INTO telegram_links (token_hash,expires_at,request_id,browser_hash)
            VALUES (%s,clock_timestamp()+interval '5 minutes',%s,%s)
            ON CONFLICT (user_id) DO UPDATE SET token_hash=excluded.token_hash,expires_at=excluded.expires_at,
            request_id=excluded.request_id,browser_hash=excluded.browser_hash,telegram_id=NULL,confirmation_hash=NULL,
            approved_at=NULL,telegram_name=NULL,telegram_username=NULL
            WHERE telegram_links.confirmed_at IS NULL RETURNING user_id""", (digest(token),request_id,digest(browser_secret))).fetchone()
        if not row:
            raise HTTPException(409, 'Disconnect your current Telegram account first')
    return {'url': f'https://t.me/{username}?start={token}', 'request_id':request_id,'browser_secret':browser_secret,'expires_in':300}


class BrowserConfirmation(BaseModel):
    request_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    browser_secret: str = Field(pattern=r'^[A-Za-z0-9_-]{43}$')
    telegram_id: str = Field(pattern=r'^[1-9][0-9]{0,15}$')


@router.post('/confirm-v2')
def confirm_v2(data: BrowserConfirmation):
    try:
        with connection() as conn:
            check_rls(conn)
            row = conn.execute("""UPDATE telegram_links SET confirmed_at=clock_timestamp(), token_hash=NULL,
                confirmation_hash=NULL,browser_hash=NULL,request_id=NULL,approved_at=NULL
                WHERE request_id=%s AND browser_hash=%s AND telegram_id=%s AND approved_at IS NOT NULL
                AND confirmed_at IS NULL AND expires_at>clock_timestamp() RETURNING telegram_id""",
                (data.request_id,digest(data.browser_secret),int(data.telegram_id))).fetchone()
            if not row:
                raise HTTPException(400,'Connection changed, expired or not approved. Create a new link.')
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409,'This Telegram account is already linked') from None
    return {'state':'linked','telegram_id':str(row['telegram_id'])}
