"""Conservative local parser for category follow-ups. No AI calls or writes."""
import re
from decimal import Decimal

GROUP = re.compile(r'\b(expenses?|investments?)\b', re.I)
AMOUNT = re.compile(r'(?:\d{1,3}(?:,\d{3})+|\d{1,12})(?:\.\d{1,2})?')

def parse_reply(text):
    text=text.strip()
    groups={('Expense' if m.lower().startswith('expense') else 'Investment') for m in GROUP.findall(text)}
    if len(groups)>1: raise ValueError('Choose one group: Expense or Investment.')
    group=next(iter(groups),None)
    rest=GROUP.sub(' ',text).strip()
    # Accept only explicit amount/group vocabulary, never extract a number from an unrelated request.
    rest=re.sub(r'\b(?:allocate|allocation|of|with|to|under|make|it|as|category|rupees|rs|in|please|change|set|budget|for|and)\b',' ',rest,flags=re.I)
    rest=rest.replace('₹','').strip(' ,.:')
    if not rest:
        if group: return group,None
        raise ValueError('Enter an allocation amount or choose Expense / Investment.')
    if not AMOUNT.fullmatch(rest): raise ValueError('Please enter an amount such as 5000 or “Investment, allocate 5000”.')
    value=int(Decimal(rest.replace(',',''))*100)
    if not 0<value<=99999999999999: raise ValueError('Enter a positive allocation within the supported limit.')
    return group,value

def plan_category(p, group, allocation, only=False):
    """Return new draft; never reinterpret an original expense as an investment."""
    q=dict(p)
    original=q.get('original')
    if group not in ('Expense','Investment'): raise ValueError('Choose Expense or Investment.')
    if type(allocation) is not int or allocation<=0: raise ValueError('Enter a positive allocation.')
    if original and not only and group!=original['group']: raise ValueError('Choose what to do with the original transaction first.')
    q.update(group=group,allocation=allocation,action='create' if only or not original else 'create_record',amount=allocation if only or not original else original['amount'])
    if original and not only: q['description']=original['description']
    return q
