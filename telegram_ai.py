"""Private local language processing for linked Telegram accounts."""
import asyncio
import re
import secrets
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
from time import monotonic
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
from telegram.ext import CommandHandler, CallbackQueryHandler
from ai_agent_v2 import interpret
import database_postgres as db
import budget_actions
from category_dialog import parse_reply, plan_category

# The running bot supplies its existing identity-lock and private-chat helpers.
def install(app, linked, private, send, money, keyboard):
    def allowed(identity):
        return bool(identity and identity[0])
    def snapshot(tid, expected=None):
        with linked(tid,expected) as identity:
            if not allowed(identity): raise ValueError('Connect your Telegram account from the dashboard first.')
            return identity,db.get_categories()
    def pending(context):
        return context.user_data.get('ai_pending')
    def valid(p,nonce):
        return p and p['nonce']==nonce and monotonic()-p['time']<=300
    async def on(update,context):
        if not private(update): return
        try:
            identity,_=await asyncio.to_thread(snapshot,update.effective_user.id)
            context.user_data['ai_enabled']=identity
            context.user_data.pop('ai_disabled',None)
            context.user_data.pop('ai_pending',None)
            context.user_data.pop('ai_previous',None)
            await send(update,'Local budget assistant enabled. Try: Movie ticket 500. Your messages are interpreted on our server, without Gemini. Send /ai_off to stop.')
        except ValueError as e: await send(update,str(e))
        except Exception: await send(update,'Local assistant unavailable.')
    async def off(update,context):
        if not private(update): return
        context.user_data['ai_disabled']=True; context.user_data.pop('ai_enabled',None); context.user_data.pop('ai_pending',None); context.user_data.pop('ai_previous',None)
        await send(update,'Local assistant disabled. Regular commands still work.')
    def atomic(tid,p,commit=False):
        with linked(tid,p['identity']):
            if not allowed(p['identity']): raise ValueError('Local assistant disabled.')
            return budget_actions.apply(p,commit)
    async def stage(update,context,p,text,rows,mode):
        p['nonce']=secrets.token_hex(12); p['time']=monotonic(); p['mode']=mode
        context.user_data['ai_pending']=p
        buttons=[[B(label,callback_data=f"ai:{key}:{p['nonce']}") for label,key in row] for row in rows]
        await send(update,text+'\nExpires in 5 minutes.',M(buttons))
    async def preview(update,context,p):
        if p['action'] in ('expense','investment'):
            _,cats=await asyncio.to_thread(snapshot,update.effective_user.id,p['identity'])
            c=next((c for c in cats if c['id']==p['cid'] and c['group_name']==p['group']),None)
            if not c: return await choices(update,context,p)
            if c['remaining']<p['amount']:
                p['extra']=p['amount']-c['remaining']
                return await stage(update,context,p,f"{c['name']} is short by {money(p['extra'])}.",[[('Top up & record','t')],[('Transfer & record','f')],[('Cancel','n')]],'short')
        text=await asyncio.to_thread(atomic,update.effective_user.id,p)
        p['expected']=text
        if p['action']=='create' and p.get('original'): text+='\nOriginal transaction will NOT be recorded.'
        rows=[[('Confirm','y'),('Cancel','n')]]
        if p['action'] in ('expense','investment'): rows.append([('Change category','c')])
        await stage(update,context,p,text,rows,'confirm')
    async def choices(update,context,p,source=False):
        _,cats=await asyncio.to_thread(snapshot,update.effective_user.id,p['identity'])
        cats=[c for c in cats if c['id']!=p['cid'] and c['remaining']>=p['extra']] if source else [c for c in cats if c['group_name']==p['group']]
        if len(cats)>50: raise ValueError('Too many categories. Use dashboard.')
        p['choices']=[c['id'] for c in cats]
        rows=[[((c['name']+' ('+c['group_name']+')')[:80],f's{i}')] for i,c in enumerate(cats)]
        if not source: rows.append([('Create '+(p.get('name') or 'new category')[:45],'a')]); rows.append([('Enter different new name','b')])
        rows.append([('Cancel','n')])
        await stage(update,context,p,'Choose funding category:' if source else ('Suggested category: '+p['name']+'\nChoose existing category or create a new one:' if p.get('name') else 'Choose existing category or create a new one:'),rows,'source' if source else 'choose')
    def local_read(tid,identity,action,cid):
        with linked(tid,identity):
            if not allowed(identity): raise ValueError('Local assistant disabled.')
            if action=='balance':
                s=db.get_summary(); return '\n'.join(f'{k}: {money(s[v])}' for k,v in [('Income','income'),('Unallocated','unallocated'),('Expense balance','expense_balance'),('To invest','investment_balance')])
            if action=='category_balance':
                c=db.get_category(cid) if cid else None
                return f"{c['name']}: {money(c['remaining'])} remaining" if c else 'Please specify an existing category.'
            if action=='categories': return '\n'.join(f"{c['name']} ({c['group_name']}): {money(c['remaining'])}" for c in db.get_categories()) or 'No categories yet.'
            return '\n'.join(f"{t['name']}: {money(t['amount'])}" for t in db.get_transactions()[:5]) or 'No transactions yet.'
    def find_records(tid,identity,r):
        with linked(tid,identity):
            if not allowed(identity): raise ValueError('Local assistant disabled.')
            income=r.action in ('edit_income','reverse_income')
            rows=db.get_income_entries() if income else db.get_transactions()
            query=r.query.strip().casefold()
            if query:
                rows=[x for x in rows if query in (' '.join(str(x.get(k) or '') for k in ('name','description','source'))).casefold()]
            if r.month:
                today=datetime.now(ZoneInfo('Asia/Kolkata')).date()
                def month_match(x):
                    if income: d=x['received_on']
                    else: d=datetime.fromisoformat(x['created_at']).replace(tzinfo=ZoneInfo('UTC')).astimezone(ZoneInfo('Asia/Kolkata')).date()
                    return d is not None and (d.year,d.month)==(today.year,today.month)
                rows=[x for x in rows if month_match(x)]
            if r.action=='spending': rows=[x for x in rows if x['group_name']=='Expense']
            if not income and r.group: rows=[x for x in rows if x['group_name']==r.group]
            if r.latest: rows=rows[:1]
            return rows
    async def record_selection(update,context,p,rows):
        if not rows: raise ValueError('No matching records. Try a shorter category, description or source.')
        income=p['action'] in ('edit_income','reverse_income')
        keys=('id','amount','source','received_on') if income else ('id','category_id','amount','description','name','group_name')
        p['records']=[{k:x[k] for k in keys} for x in rows[:20]]
        buttons=[]
        for i,x in enumerate(p['records']):
            label=f"#{x['id']} {x.get('source',x.get('name',''))} {money(x['amount'])}"
            if income: label+=f" {x['received_on']}"
            else: label+=f" {x['description'] or ''}"
            buttons.append([(label[:90],f'r{i}')])
        buttons.append([('Cancel','n')])
        await stage(update,context,p,'Select the exact record to change (up to 20 matches):',buttons,'records')
    def free_amount(tid,identity):
        with linked(tid,identity):
            if not allowed(identity): raise ValueError('Local assistant disabled.')
            return db.get_unallocated()
    def original_note(p):
        o=p.get('original')
        return (f"\nOriginal {o['group'].lower()}: {money(o['amount'])} — {o['description']}" if o else '')
    async def ask_group(update,context,p):
        await stage(update,context,p,f"Create {p['name']}. Which group should it belong to?\nExpense = spending; Investment = saving/investing."+original_note(p),[[('Expense','e'),('Investment','i')],[('Cancel','n')]],'group')
    async def ask_allocation(update,context,p):
        free=await asyncio.to_thread(free_amount,update.effective_user.id,p['identity'])
        await stage(update,context,p,f"Allocate to {p['name']} ({p['group']}).\nUnallocated: {money(free)}"+original_note(p)+"\nEnter an amount, e.g. 5000. You can also change the group.",[[('Expense','e'),('Investment','i')],[('Cancel','n')]],'allocation')
    async def finish_category(update,context,p,only=False):
        if p.get('allocation') is None: return await ask_allocation(update,context,p)
        o=p.get('original')
        if o and p['group']!=o['group'] and not only:
            return await stage(update,context,p,f"{p['name']} will be {p['group']} with {money(p['allocation'])} allocated."+original_note(p)+"\nThe original transaction belongs to a different group. What should I do?",[[('Create category only','o')],[('Use original group & record','g')],[('Choose another category for original','j')],[('Cancel','n')]],'conflict')
        try:
            q=plan_category(p,p['group'],p['allocation'],only)
            await preview(update,context,q)
        except ValueError as e:
            await send(update,str(e)+' No changes made; you can correct the allocation.')
            await ask_allocation(update,context,p)
    async def begin_category(update,context,p):
        if p['action'] in ('expense','investment') and not p.get('original'):
            p['original']={k:p[k] for k in ('group','amount','description','action')}
        p['allocation']=None if p.get('original') else p.get('allocation')
        if not p.get('name'):
            return await stage(update,context,p,'What should the new category be called?'+original_note(p),[[('Cancel','n')]],'name')
        await ask_group(update,context,p)
    async def category_reply(update,context,p,text):
        mode=p['mode']
        if mode=='name':
            if not 1<=len(text)<=80 or not any(c.isalpha() for c in text): raise ValueError('Enter a category name (1–80 characters).')
            p['name']=text; return await ask_group(update,context,p)
        group,amount=parse_reply(text)
        if mode=='group' and group is None: raise ValueError('Please choose Expense or Investment first.')
        if group: p['group']=group
        if amount is not None: p['allocation']=amount
        if mode=='conflict' and group is None: raise ValueError('Choose what to do with the original transaction using the buttons.')
        await finish_category(update,context,p)
    async def text_handler(update,context):
        if not private(update): return
        old=context.user_data.get('ai_pending'); context.user_data.pop('pending',None)
        identity=context.user_data.get('ai_enabled')
        if context.user_data.get('ai_disabled'): await send(update,'Local assistant disabled. Use /ai_on to enable it.'); return
        if not identity:
            try:
                identity,_=await asyncio.to_thread(snapshot,update.effective_user.id)
                context.user_data['ai_enabled']=identity
            except ValueError as e: await send(update,str(e)); return
            except Exception: await send(update,'Unable to verify your linked account.'); return
        text=update.message.text.strip()
        if text.startswith('/') or not 0<len(text)<=500: await send(update,'Send one financial request, up to 500 characters.'); return
        if text.casefold() in ('cancel','cancel everything','start over','new request'):
            context.user_data.pop('ai_pending',None); context.user_data.pop('ai_previous',None)
            await send(update,'Cancelled pending request. No change made. Send a new request.'); return
        if old and monotonic()-old['time']<=300:
            if old['identity']!=identity:
                context.user_data.pop('ai_pending',None); await send(update,'Account changed. Start a new request.'); return
            if old.get('mode') in ('name','group','allocation','conflict'):
                try:
                    await asyncio.to_thread(snapshot,update.effective_user.id,old['identity'])
                    await category_reply(update,context,dict(old),text)
                except ValueError as e: await send(update,str(e)+' Your pending request is still available. Use Cancel to start over.')
                except Exception: await send(update,'Request unavailable. No change made. Your pending request is still available.')
                return
            await send(update,'You have a pending request. Use its buttons or type Cancel before starting another request.'); return
        if old:
            context.user_data.pop('ai_pending',None)
            await send(update,'Previous request expired without saving. Processing your new message.')
        if monotonic()-context.user_data.get('ai_last',-10000)<5: await send(update,'Please space AI requests at least 5 seconds apart.'); return
        context.user_data['ai_last']=monotonic()
        try:
            identity,cats=await asyncio.to_thread(snapshot,update.effective_user.id,identity)
            previous=context.user_data.pop('ai_previous',None)
            prior=previous[2] if previous and previous[0]==identity and monotonic()-previous[1]<=300 else None
            r=await asyncio.wait_for(interpret(text,cats,prior),timeout=40)
            # Recheck linked identity before using the parsed intent.
            await asyncio.to_thread(snapshot,update.effective_user.id,identity)
            if r.action=='clarify':
                context.user_data['ai_previous']=(identity,monotonic(),text if not prior else (prior+' / '+text)[-1000:])
                await send(update,'I could not interpret that safely. Try one request, e.g. Petrol 500, Add category, or Move 1000 from Petrol to Groceries. For an income date, reply Today or Yesterday.'); return
            if r.action in ('search','spending'):
                rows=await asyncio.to_thread(find_records,update.effective_user.id,identity,r)
                if r.action=='spending': await send(update,f"Matching expenses: {len(rows)}\nTotal: {money(sum(x['amount'] for x in rows))}",keyboard())
                else: await send(update,'\n'.join(f"#{x['id']} {x['name']}: {money(x['amount'])} — {x['description'] or ''} ({x['created_at']} UTC)" for x in rows[:20]) or 'No matches.',keyboard())
                return
            if r.action in ('edit_transaction','reverse_transaction','edit_income','reverse_income'):
                if not r.query.strip() and not r.latest: raise ValueError('Specify a record or say last/latest.')
                amount=None
                if r.amount is not None:
                    if not re.fullmatch(r'[0-9]{1,12}(\.[0-9]{1,2})?',r.amount) or Decimal(r.amount)<=0: raise ValueError('Invalid corrected amount.')
                    amount=int(Decimal(r.amount)*100)
                p={'identity':identity,'action':r.action,'amount':amount,'cid':r.category_id,'new_description':r.new_description,'source':r.source.strip(),'date':date.fromisoformat(r.received_on) if r.received_on else None}
                if r.action=='edit_transaction' and amount is None and r.category_id is None and r.new_description is None: raise ValueError('Specify what to change.')
                if r.action=='edit_income' and amount is None and not p['source'] and p['date'] is None: raise ValueError('Specify what to change.')
                rows=await asyncio.to_thread(find_records,update.effective_user.id,identity,r)
                await record_selection(update,context,p,rows); return
            if r.action in ('balance','category_balance','categories','history'):
                await send(update,await asyncio.to_thread(local_read,update.effective_user.id,identity,r.action,r.category_id),keyboard()); return
            if r.action=='greeting': await send(update,'Hello! Try an expense, investment, income or balance request.'); return
            if r.action not in ('expense','investment','income','create','increase','reduce','transfer'): await send(update,'Please restate one financial request at a time.'); return
            if r.action=='create':
                allocation=None
                if r.amount is not None:
                    _,allocation=parse_reply(r.amount)
                p={'identity':identity,'action':'create','name':r.category_name,'group':r.group,'allocation':allocation,'amount':allocation,'description':'','cid':None}
                if not p['name']: return await begin_category(update,context,p)
                if not p['group']: return await ask_group(update,context,p)
                return await finish_category(update,context,p)
            if not r.amount or not re.fullmatch(r'[0-9]{1,12}(\.[0-9]{1,2})?',r.amount) or Decimal(r.amount)<=0: raise ValueError('Specify a positive amount with up to two decimal places.')
            p={'identity':identity,'action':r.action,'amount':int(Decimal(r.amount)*100),'description':r.description,'cid':r.category_id,'group':'Expense' if r.action=='expense' else 'Investment','name':r.category_name,'from_id':r.from_id}
            if r.action=='income':
                if not r.source.strip() or not r.received_on:
                    context.user_data['ai_previous']=(identity,monotonic(),text if not prior else (prior+' / '+text)[-1000:])
                    await send(update,'What is the income source and received date?' if not r.source.strip() and not r.received_on else ('What is the income source?' if not r.source.strip() else 'When did you receive it?')); return
                p.update(source=r.source.strip(),date=date.fromisoformat(r.received_on)); await preview(update,context,p); return
            if r.action in ('create','increase','reduce','transfer'):
                if r.action=='create': p['group']=r.group
                await preview(update,context,p); return
            if not any(c['id']==p['cid'] and c['group_name']==p['group'] for c in cats):
                if not p['name'] and p['group']=='Expense' and re.search(r'\b(movie|cinema|film ticket)\b',text,re.I): p['name']='Entertainment'
                await choices(update,context,p)
            else: await preview(update,context,p)
        except ValueError as e: await send(update,str(e) if len(str(e))<250 else 'Invalid request. Please restate it.')
        except Exception: await send(update,'AI unavailable. No financial change made. Regular commands still work.')
    def commit(tid,p):
        with linked(tid,p['identity']):
            if not allowed(p['identity']): raise ValueError('Local assistant disabled.')
            return 'Saved successfully.\n'+budget_actions.apply(p,True)
    async def callback(update,context):
        q=update.callback_query
        if not private(update): await q.answer('Private chats only.'); return
        await q.answer(); parts=q.data.split(':'); p=pending(context)
        if not valid(p,parts[2]) or context.user_data.get('ai_enabled')!=p['identity']: await send(update,'Request expired or already used.'); return
        context.user_data.pop('ai_pending',None)
        if parts[1]=='n': await send(update,'Cancelled. No change made.'); return
        key=parts[1]; mode=p['mode']
        try:
            await asyncio.to_thread(snapshot,update.effective_user.id,p['identity'])
            if key=='c' and mode=='confirm': await choices(update,context,p); return
            if key in ('a','b') and mode=='choose':
                if key=='b': p['name']=''
                await begin_category(update,context,p)
                return
            if key in ('e','i') and mode in ('group','allocation','conflict'):
                p['group']='Expense' if key=='e' else 'Investment'; await finish_category(update,context,p); return
            if key=='o' and mode=='conflict': await finish_category(update,context,p,True); return
            if key=='g' and mode=='conflict': p['group']=p['original']['group']; await finish_category(update,context,p); return
            if key=='j' and mode=='conflict':
                p.update(p.pop('original')); p['cid']=None; p['name']=''; p.pop('allocation',None)
                await choices(update,context,p); return
            if key.startswith('r') and mode=='records':
                old=p['records'][int(key[1:])]; p['old']=old; p['rid']=old['id']; await preview(update,context,p); return
            if key=='t' and mode=='short': p['action']='topup'; await preview(update,context,p); return
            if key=='f' and mode=='short': await choices(update,context,p,True); return
            if key.startswith('s') and mode in ('choose','source'):
                chosen=p['choices'][int(key[1:])]
                if mode=='source': p['from_id']=chosen; p['action']='transfer_record'
                else: p['cid']=chosen
                await preview(update,context,p); return
            if key!='y' or mode!='confirm': return
            await send(update,await asyncio.to_thread(commit,update.effective_user.id,p),keyboard())
        except ValueError as e:
            if key!='y': context.user_data['ai_pending']=p
            await send(update,str(e))
        except Exception: await send(update,'Unable to verify result. Check dashboard before retrying.')
    app.add_handler(CommandHandler('ai_on',on))
    app.add_handler(CommandHandler('ai_off',off))
    app.add_handler(CallbackQueryHandler(callback,pattern=r'^ai:(?:[yncatfbeiogj]|[sr][0-9]{1,2}):[0-9a-f]{24}$'))
    return text_handler
