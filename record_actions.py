"""Record edits and income operations; caller holds per-user advisory lock."""
from decimal import Decimal
from datetime import date

def money(n): return f'₹{Decimal(n)/100:,.2f}'

def apply_record(conn,p,commit):
    action=p['action']; amount=p.get('amount'); rid=p.get('rid')
    def check_amount(n):
        if type(n) is not int or not 0<n<=99999999999999: raise ValueError('Invalid amount.')
    def finish(text,sql,args):
        if commit:
            if text!=p.get('expected'): raise ValueError('Records changed since preview. Start again.')
            conn.execute(sql,args)
        return text
    if action in ('income','edit_income','reverse_income'):
        total=conn.execute('SELECT COALESCE(SUM(amount),0)::bigint AS n FROM income').fetchone()['n']
        allocated=conn.execute('SELECT COALESCE(SUM(allocated),0)::bigint AS n FROM categories').fetchone()['n']
        if action=='income':
            check_amount(amount); source=p['source']; received=p['date']; old_amount=0
        else:
            old=conn.execute('SELECT id,amount,source,received_on FROM income WHERE id=%s',(rid,)).fetchone()
            if not old or dict(old)!=p['old']: raise ValueError('Income changed or no longer exists.')
            old_amount=old['amount']; source=p.get('source') or old['source']; received=p.get('date') or old['received_on']; amount=old_amount if amount is None else amount
        if action=='reverse_income':
            new_total=total-old_amount
            if new_total<allocated: raise ValueError('Income cannot be lower than allocated money.')
            return finish(f"Reverse income #{rid}: {old['source']} {money(old_amount)} ({old['received_on']})\nIncome after: {money(new_total)}\nUnallocated after: {money(new_total-allocated)}",'DELETE FROM income WHERE id=%s',(rid,))
        check_amount(amount)
        if not 1<=len(source.strip())<=120 or (received is not None and type(received) is not date): raise ValueError('Invalid income source or date.')
        new_total=total-old_amount+amount
        if new_total<allocated: raise ValueError('Income cannot be lower than allocated money.')
        text=f'{"Add" if action=="income" else "Edit"} income\nSource: {source}\nAmount: {money(amount)}\nReceived: {received}\nIncome after: {money(new_total)}\nUnallocated after: {money(new_total-allocated)}'
        if action=='income': return finish(text,'INSERT INTO income(amount,source,received_on) VALUES (%s,%s,%s)',(amount,source,received))
        return finish(f"Original #{rid}: {old['source']} {money(old_amount)} ({old['received_on']})\n"+text,'UPDATE income SET amount=%s,source=%s,received_on=%s WHERE id=%s',(amount,source,received,rid))
    old=conn.execute('SELECT t.id,t.category_id,t.amount,t.description,c.name,c.group_name FROM transactions t JOIN categories c ON c.id=t.category_id WHERE t.id=%s',(rid,)).fetchone()
    if not old or dict(old)!=p['old']: raise ValueError('Transaction changed or no longer exists.')
    def available(cid):
        row=conn.execute('SELECT c.name,c.group_name,c.allocated,COALESCE(SUM(t.amount),0)::bigint AS used FROM categories c LEFT JOIN transactions t ON t.category_id=c.id WHERE c.id=%s GROUP BY c.id',(cid,)).fetchone()
        if not row: raise ValueError('Category not found.')
        return row,row['allocated']-row['used']
    original,remaining=available(old['category_id'])
    text=f"Original #{rid}: {old['name']} {money(old['amount'])}\nDescription: {old['description']}"
    if action=='reverse_transaction': return finish(text+f'\nReverse permanently?\nCategory remaining after: {money(remaining+old["amount"])}','DELETE FROM transactions WHERE id=%s',(rid,))
    cid=p.get('cid') or old['category_id']; amount=old['amount'] if amount is None else amount; check_amount(amount)
    desc=old['description'] if p.get('new_description') is None else p['new_description']
    if len(desc or '')>500: raise ValueError('Description too long.')
    target,free=available(cid); free+=old['amount'] if cid==old['category_id'] else 0
    if amount>free: raise ValueError('Updated amount exceeds category limit.')
    text+=f'\nNew: {target["name"]} ({target["group_name"]}) {money(amount)}\nDescription: {desc}\nTarget remaining after: {money(free-amount)}'
    if cid!=old['category_id']: text+=f'\nOriginal remaining after: {money(remaining+old["amount"])}'
    return finish(text,'UPDATE transactions SET category_id=%s,amount=%s,description=%s WHERE id=%s',(cid,amount,desc,rid))
