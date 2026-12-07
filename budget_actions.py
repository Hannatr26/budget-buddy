"""Atomic budget operations using the existing RLS connection and advisory lock."""
import database_postgres as db
from decimal import Decimal

def apply(p, commit=False):
    with db.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(current_setting('budget_buddy.user_id'), 721947))")
        if commit:
            if not conn.execute("SELECT row_security_active('budget_buddy.ai_receipts'::regclass) AS active").fetchone()['active']:
                raise RuntimeError('Receipt security inactive')
            row=conn.execute('INSERT INTO ai_receipts(nonce) VALUES (%s) ON CONFLICT DO NOTHING RETURNING nonce',(p['nonce'],)).fetchone()
            if not row: raise ValueError('Already confirmed. Check dashboard.')
        if p['action'] in ('income','edit_income','reverse_income','edit_transaction','reverse_transaction'):
            from record_actions import apply_record
            return apply_record(conn,p,commit)
        return _apply(conn,p,commit)

def _apply(conn,p,commit):
        cats={c['id']:dict(c) for c in conn.execute('SELECT c.id,c.name,c.group_name,c.allocated,COALESCE(SUM(t.amount),0)::bigint AS used FROM categories c LEFT JOIN transactions t ON t.category_id=c.id GROUP BY c.id').fetchall()}
        income=conn.execute('SELECT COALESCE(SUM(amount),0)::bigint AS total FROM income').fetchone()['total']
        free=income-sum(c['allocated'] for c in cats.values())
        action=p['action']; amount=p['amount']; group=p.get('group'); cid=p.get('cid'); c=cats.get(cid)
        if type(amount) is not int or not 0<amount<=99999999999999: raise ValueError('Invalid amount.')
        def fmt(n): return f'₹{Decimal(n)/100:,.2f}'
        def require(c):
            if not c: raise ValueError('Category not found.')
            return c
        def change(c,n):
            if c['allocated']+n<c['used']: raise ValueError('Cannot reduce below money already used.')
            if commit: conn.execute('UPDATE categories SET allocated=allocated+%s WHERE id=%s',(n,c['id']))
        def record(cid):
            if commit: conn.execute('INSERT INTO transactions(category_id,amount,description) VALUES (%s,%s,%s)',(cid,amount,p.get('description','')))
        if action in ('create','create_record'):
            name=p['name'].strip(); allocation=p.get('allocation',amount)
            if not 1<=len(name)<=80 or group not in ('Expense','Investment'): raise ValueError('Invalid category.')
            if any(x['name'].casefold()==name.casefold() and x['group_name']==group for x in cats.values()): raise ValueError('Category already exists.')
            if type(allocation) is not int or allocation<amount or allocation>free: raise ValueError('Allocation must cover the expense and fit unallocated funds.')
            text=f'Create {name} ({group})\nAllocate {fmt(allocation)}\nUnallocated after: {fmt(free-allocation)}'
            if action=='create_record': text+=f"\nRecord {fmt(amount)}: {p.get('description','')}\nCategory remaining: {fmt(allocation-amount)}"
            if commit:
                new=conn.execute('INSERT INTO categories(name,group_name,allocated) VALUES (%s,%s,%s) RETURNING id',(name,group,allocation)).fetchone()['id']
                if action=='create_record': record(new)
        elif action in ('increase','reduce','transfer','topup','transfer_record','expense','investment'):
            c=require(c); remaining=c['allocated']-c['used']; name=c['name']
            if action in ('expense','investment','topup','transfer_record') and c['group_name']!=group: raise ValueError('Incorrect category type.')
            if action in ('increase','reduce'):
                n=amount if action=='increase' else -amount
                if n>free: raise ValueError('Insufficient unallocated funds.')
                change(c,n); text=f'{action.title()} {name} allocation by {fmt(amount)}\nNew allocation: {fmt(c["allocated"]+n)}\nUnallocated after: {fmt(free-n)}'
            elif action=='transfer':
                src=require(cats.get(p.get('from_id')))
                if src['id']==cid: raise ValueError('Choose different categories.')
                change(src,-amount); change(c,amount); text=f'Transfer {fmt(amount)} from {src["name"]} to {name}\nSource remaining: {fmt(src["allocated"]-src["used"]-amount)}\nTarget remaining: {fmt(remaining+amount)}'
            else:
                extra=p.get('extra',0)
                if action=='topup':
                    if extra<=0 or extra>free: raise ValueError('Insufficient unallocated funds.')
                    change(c,extra)
                elif action=='transfer_record':
                    src=require(cats.get(p.get('from_id')))
                    if src['id']==cid or extra<=0: raise ValueError('Invalid transfer.')
                    change(src,-extra); change(c,extra)
                else: extra=0
                if remaining+extra<amount: raise ValueError('Insufficient category balance.')
                text=f'Record {fmt(amount)} in {name}\nDescription: {p.get("description", "")}\nRemaining after: {fmt(remaining+extra-amount)}'
                if action=='topup': text+=f'\nTop up from unallocated: {fmt(extra)}'
                if action=='transfer_record': text+=f'\nTransfer from {src["name"]}: {fmt(extra)}'
                if c['group_name']=='Expense' and (c['used']+amount)*100 >= (c['allocated']+extra)*80: text+='\nWarning: 80% or more of expense allocation used.'
                record(cid)
        else: raise ValueError('Unsupported budget action.')
        if commit and text!=p.get('expected'): raise ValueError('Budget changed since preview. Please start again.')
        return text
