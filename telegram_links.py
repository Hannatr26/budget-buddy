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
        row = conn.execute('SELECT telegram_id, confirmed_at, expires_at > now() AS valid FROM telegram_links').fetchone()
    if not row:
        return {'state': 'unlinked'}
    if row['confirmed_at']:
        return {'state': 'linked', 'telegram_id': str(row['telegram_id'])}
    if not row['valid']:
        return {'state': 'expired'}
    return {'state': 'claimed' if row['telegram_id'] else 'pending', 'telegram_id': str(row['telegram_id']) if row['telegram_id'] else None}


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
            expires_at=excluded.expires_at, telegram_id=NULL, confirmation_hash=NULL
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
