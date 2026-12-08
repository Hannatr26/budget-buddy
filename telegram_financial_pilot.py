"""Controlled Telegram financial pilot; run instead of telegram_link_bot.py."""
import asyncio
import os
import re
import secrets
from decimal import Decimal
from time import monotonic
from contextlib import contextmanager
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
import database_postgres as db
from telegram_link_bot import start as link_start, dashboard, private, verify_bot, keyboard, db_call, link_decision

@contextmanager
def linked(telegram_id, expected=None):
    uid = db_call('SELECT budget_buddy.resolve_telegram_user(%s)', (telegram_id,))
    if uid is None:
        raise ValueError('Connect Telegram from your signed-in dashboard first.')
    token = db.current_user_id.set(str(uid))
    try:
        # Hold a row lock until the financial operation finishes. Unlink/relink waits.
        with db.connect() as conn:
            row = conn.execute('SELECT confirmed_at FROM telegram_links WHERE telegram_id=%s AND confirmed_at IS NOT NULL FOR SHARE', (telegram_id,)).fetchone()
            if not row:
                raise ValueError('Connection changed. Please try again.')
            identity = (str(uid), row['confirmed_at'])
            if expected is not None and identity != expected:
                raise ValueError('Connection changed. Please create a new request.')
            yield identity
    finally:
        db.current_user_id.reset(token)

def money(p):
    return f'₹{Decimal(p)/100:,.2f}'

def read(tid, kind):
    with linked(tid):
        if kind == 'balance':
            s = db.get_summary()
            return '\n'.join(f'{label}: {money(s[key])}' for label,key in [('Income','income'),('Unallocated','unallocated'),('Spent','total_spent'),('Invested','total_invested'),('Expense balance','expense_balance'),('To invest','investment_balance'),('Remaining income','remaining_income')])
        if kind == 'categories':
            return '\n'.join(f"#{c['id']} {c['name']} ({c['group_name']}): {money(c['remaining'])} available" for c in db.get_categories()) or 'No categories yet.'
        return '\n'.join(f"#{t['id']} {t['name']}: {money(t['amount'])}" for t in db.get_transactions()[:5]) or 'No transactions yet.'

async def send(update, text, markup=None):
    for i in range(0,len(text),3000):
        await update.effective_message.reply_text(text[i:i+3000], reply_markup=markup if i+3000>=len(text) else None)

async def reader(update, context):
    if not private(update): return
    try:
        await send(update, await asyncio.to_thread(read, update.effective_user.id, update.message.text.split()[0].split('@')[0][1:]), keyboard())
    except ValueError as e: await send(update,str(e),keyboard())
    except Exception: await send(update,'Unable to retrieve budget. Try again later.')

def prepare(tid, cid, amount, description, group):
    with linked(tid) as identity:
        c=db.get_category(cid)
        if not c or c['group_name'] != group: raise ValueError('Select a category of the correct type using /categories.')
        if amount>c['remaining']: raise ValueError('Insufficient category balance.')
        return identity,c['name']

def execute(tid,p):
    with linked(tid,p['identity']):
        c=db.get_category(p['cid'])
        if not c or c['group_name']!=p['group'] or c['name']!=p['name']: raise ValueError('Category changed. Create a new request.')
        db.add_transaction(p['cid'],p['amount'],p['description'])
        return c['name']

async def record(update,context):
    if not private(update): return
    try:
        context.user_data.pop('ai_pending',None)
        args=context.args
        if len(args)<2 or not re.fullmatch(r'[0-9]{1,18}',args[0]) or not re.fullmatch(r'[0-9]{1,12}(\.[0-9]{1,2})?',args[1]): raise ValueError('Use /expense CATEGORY_ID AMOUNT description or /invest CATEGORY_ID AMOUNT description. See /categories.')
        cid=int(args[0]); amount=int(Decimal(args[1])*100)
        if cid<=0 or amount<=0: raise ValueError('Use a positive category ID and amount.')
        description=' '.join(args[2:])
        if len(description)>500: raise ValueError('Description is too long.')
        group='Expense' if update.message.text.split()[0].split('@')[0]=='/expense' else 'Investment'
        identity,name=await asyncio.to_thread(prepare,update.effective_user.id,cid,amount,description,group)
        nonce=secrets.token_hex(16)
        context.user_data['pending']={'identity':identity,'cid':cid,'amount':amount,'description':description,'group':group,'name':name,'nonce':nonce,'time':monotonic()}
        markup=InlineKeyboardMarkup([[InlineKeyboardButton('Confirm',callback_data='yes:'+nonce),InlineKeyboardButton('Cancel',callback_data='no:'+nonce)]])
        await send(update,f'Record {group.lower()}?\n{name}: {money(amount)}\nDescription: {description or "-"}\nExpires in 5 minutes.',markup)
    except ValueError as e: await send(update,str(e))
    except Exception: await send(update,'Unable to prepare request. No transaction recorded.')

async def confirm(update,context):
    q=update.callback_query
    if not private(update):
        await q.answer('Private chats only.'); return
    await q.answer()
    p=context.user_data.get('pending')
    if not p or q.data.split(':',1)[1]!=p['nonce']:
        await send(update,'This confirmation is no longer active.'); return
    context.user_data.pop('pending',None)
    if q.data.startswith('no:') or monotonic()-p['time']>300:
        await send(update,'Cancelled or expired. No transaction recorded.'); return
    try:
        name=await asyncio.to_thread(execute,update.effective_user.id,p)
    except ValueError as e: await send(update,str(e)); return
    except Exception: await send(update,'Could not verify the result. Check /history before retrying.'); return
    await send(update,f"Recorded {money(p['amount'])} in {name}.",keyboard())

async def start(update,context):
    if not private(update): return
    context.user_data.pop('pending',None)
    context.user_data.pop('ai_pending',None)
    context.user_data.pop('ai_previous',None)
    if context.args: await link_start(update,context); return
    await send(update,'Budget Buddy\nConnect through your dashboard first.\nTry: Petrol 500, show my balance, or add category.\n/ai_on - enable local assistant\n/ai_off - pause local assistant for this bot session\n/balance - summary\n/categories - category IDs\n/history - recent transactions\n/expense ID AMOUNT description\n/invest ID AMOUNT description\n/dashboard - website',keyboard())

async def other(update,context):
    if private(update): await send(update,'Use /start for available commands. Natural language is not enabled in this pilot.')

if __name__=='__main__':
    app=Application.builder().token(os.environ['TELEGRAM_BOT_TOKEN']).post_init(verify_bot).concurrent_updates(False).build()
    for cmd,handler in [('start',start),('dashboard',dashboard),('balance',reader),('categories',reader),('history',reader),('expense',record),('invest',record)]: app.add_handler(CommandHandler(cmd,handler))
    app.add_handler(CallbackQueryHandler(link_decision,pattern=r'^link(yes|no):[0-9a-f]{32}$'))
    app.add_handler(CallbackQueryHandler(confirm,pattern=r'^(yes|no):[0-9a-f]{32}$'))
    from telegram_ai import install
    ai_text=install(app,linked,private,send,money,keyboard)
    app.add_handler(MessageHandler(filters.TEXT,ai_text))
    app.run_polling(drop_pending_updates=True,allowed_updates=['message','callback_query'])
