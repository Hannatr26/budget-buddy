"""Linking-only pilot. Do not run alongside the legacy Telegram poller."""
import asyncio
import hashlib
import os
import re
import secrets
from pathlib import Path
import psycopg
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters

load_dotenv(Path(__file__).resolve().parent / '.env', interpolate=False)
DASHBOARD = 'https://budget-buddy-ljqs.netlify.app'


def digest(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def db_call(query, params):
    if os.environ.get('DB_SSLMODE') != 'verify-full':
        raise RuntimeError('Full database TLS verification required')
    with psycopg.connect(host=os.environ['DB_HOST'], port=os.getenv('DB_PORT', '5432'),
        dbname=os.getenv('DB_NAME', 'postgres'), user=os.environ['DB_APP_USER'],
        password=os.environ['DB_APP_PASSWORD'], sslmode='verify-full',
        sslrootcert=os.environ['DB_SSLROOTCERT'], connect_timeout=15) as conn:
        if conn.execute('SELECT current_user, session_user').fetchone() != ('budget_buddy_app', 'budget_buddy_app'):
            raise RuntimeError('Restricted application login required')
        return conn.execute(query, params).fetchone()[0]


def keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton('Open Dashboard', url=DASHBOARD)]])


def private(update):
    return update.effective_chat and update.effective_chat.type == 'private' and update.effective_user and update.effective_message


async def start(update, context):
    if not private(update):
        return
    try:
        if context.args:
            token = context.args[0]
            if len(context.args) != 1 or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
                await update.effective_message.reply_text('Invalid link. Generate a new link in your dashboard.', reply_markup=keyboard())
                return
            code = secrets.token_hex(8)
            claimed = await asyncio.to_thread(db_call, 'SELECT budget_buddy.claim_telegram_link(%s,%s,%s)', (digest(token), update.effective_user.id, digest(code)))
            if claimed:
                await update.effective_message.reply_text('Return to your signed-in Budget Buddy dashboard. Enter this confirmation code there (valid until the original link expires):\n\n' + code + '\n\nDo not share this code. No financial access is enabled yet.', reply_markup=keyboard())
                return
            await update.effective_message.reply_text('Link invalid, expired, used, or this Telegram account is already connected. Check your dashboard.', reply_markup=keyboard())
            return
        linked = await asyncio.to_thread(db_call, 'SELECT budget_buddy.telegram_is_linked(%s)', (update.effective_user.id,))
        await update.effective_message.reply_text('Telegram account linked. Financial commands are coming in the next upgrade.' if linked else 'Sign in to Budget Buddy and choose Connect Telegram to begin.', reply_markup=keyboard())
    except Exception:
        await update.effective_message.reply_text('Linking service unavailable. Try again later or create a fresh link.', reply_markup=keyboard())


async def dashboard(update, context):
    if private(update):
        await update.effective_message.reply_text('Open your Budget Buddy dashboard:', reply_markup=keyboard())


async def other(update, context):
    if private(update):
        await update.effective_message.reply_text('This is the linking-only test bot. Financial commands are not enabled yet. Use /start or /dashboard.', reply_markup=keyboard())


async def verify_bot(application):
    me = await application.bot.get_me()
    expected = os.environ['TELEGRAM_BOT_USERNAME'].lstrip('@').lower()
    if not me.username or me.username.lower() != expected:
        raise RuntimeError('Bot username does not match TELEGRAM_BOT_USERNAME')


if __name__ == '__main__':
    app = Application.builder().token(os.environ['TELEGRAM_BOT_TOKEN']).post_init(verify_bot).build()
    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('dashboard', dashboard))
    app.add_handler(MessageHandler(filters.ALL, other))
    app.run_polling(drop_pending_updates=True, allowed_updates=['message'])
