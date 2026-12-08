"""Local, deterministic English budget intent parser. No network or model calls."""
import re
from datetime import datetime, timedelta, date
from decimal import Decimal
from zoneinfo import ZoneInfo
from typing import Literal
from pydantic import BaseModel, Field

class Intent(BaseModel):
    action: Literal['expense','investment','income','balance','category_balance','categories','history','clarify','unsupported','greeting','create','increase','reduce','transfer','edit_transaction','reverse_transaction','edit_income','reverse_income','search','spending']
    query: str = Field(default='', max_length=120)
    latest: bool = False
    month: bool = False
    new_description: str | None = Field(default=None,max_length=500)
    category_name: str = Field(default='',max_length=80)
    group: Literal['Expense','Investment'] | None = None
    from_id: int | None = None
    amount: str | None = None
    category_id: int | None = None
    description: str = Field(default='',max_length=500)
    source: str = Field(default='',max_length=120)
    received_on: str | None = None

# Accept plain amounts or valid Western/Indian comma grouping, never round.
NUM=r'(?:[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})(?:\.[0-9]{1,2})?'
M=r'(?:₹\s*|rs\.?\s*|inr\s*)?('+NUM+r')(?:\s*(?:rupees|inr))?'
ALIASES={ 'Entertainment':('movie','cinema','film','movie ticket'), 'Groceries':('grocery','groceries','vegetables','supermarket'), 'Petrol':('petrol','fuel','diesel'), 'Healthcare':('doctor','consultation','medicine','hospital','medical'), 'Transport':('bus','taxi','uber','train'), 'Dining':('restaurant','dinner','lunch','coffee','food'), 'Mutual Funds':('mutual fund','mutual funds','sip'), 'Gym':('gym',)}
def norm(s): return ' '.join(s.casefold().split())
def has(s,word): return bool(re.search(r'(?<!\w)'+re.escape(norm(word))+r'(?!\w)',norm(s)))
def group_of(s):
    groups=[g for g in ('Expense','Investment') if re.search(r'\b'+g.lower()+r's?\b',s,re.I)]
    return groups[0] if len(groups)==1 else None

def amount(s):
    v=Decimal(s.replace(',',''))
    if not 0<v<=Decimal('999999999999.99'): raise ValueError('Invalid amount')
    return format(v,'f')

def matchcat(s,cats,group=None,exact=False):
    qualifier=re.fullmatch(r'(.+?)\s+(?:under|in)\s+(expense|investment)',s,re.I)
    if qualifier:
        qg=qualifier[2].title()
        if group and group!=qg: return None
        group=qg; s=qualifier[1]
    pool=[c for c in cats if group is None or c['group_name']==group]
    matches=[c for c in pool if norm(c['name'])==norm(s)]
    if not matches and not exact:
        matches=[c for c in pool if has(s,c['name'])]
        if not matches:
            aliases=[name for name,words in ALIASES.items() if any(has(s,w) for w in words)]
            matches=[c for c in pool if any(norm(c['name'])==norm(a) or norm(c['name'])=='test '+norm(a) for a in aliases)]
    return matches[0]['id'] if len(matches)==1 else None

def suggestion(s):
    names=[name for name,words in ALIASES.items() if any(has(s,w) for w in words)]
    return names[0] if len(names)==1 else ''

def clean(s): return s.strip(' ,:').strip()
def parse(text,cats,previous=None):
    t=' '.join(text.strip().split()); l=t.casefold(); C=lambda:Intent(action='clarify')
    if not t or len(t)>500 or '\n' in text: return C()
    # Reject negation, multiple instructions and hypothetical/planned spending.
    if re.search(r"\b(?:don't|do not|not|never|maybe|if|would|could|should|tomorrow|plan|planning|will|then|also)\b|[;\n]",l): return C()
    if l in ('hi','hello','hey'): return Intent(action='greeting')
    if l in ('balance','my balance','show balance','show my balance','budget summary','show my budget','unallocated balance','how much is left','how much money is left'): return Intent(action='balance')
    if l in ('categories','show categories','show my categories','list categories','list my categories'): return Intent(action='categories')
    if l in ('history','show history','show recent transactions','show my transactions','recent transactions'): return Intent(action='history')
    m=re.fullmatch(r'(?:how much (?:is|do i have) left in|balance (?:in|of|for)|remaining (?:in|for)) (.+?)\??',t,re.I)
    if m:
        cid=matchcat(m[1],cats)
        return Intent(action='category_balance',category_id=cid) if cid else C()
    if l in ('how much have i spent this month?','how much have i spent this month','total spending this month','monthly spending'): return Intent(action='spending',month=True)
    m=re.fullmatch(r'(?:show|search|find) (?:all )?(?:my )?(.+?) (?:expenses|transactions|spending)',t,re.I)
    if m: return Intent(action='search',query=m[1][:120],group='Expense' if l.endswith(' expenses') or l.endswith(' spending') else None)
    # Explicit category creation; group is never inferred for standalone creation.
    if re.match(r'^(?:add|create|new)\b',l) and re.search(r'\bcategory\b',l):
        if len(re.findall(r'\b(?:expense|investment)s?\b',l))>1: return C()
        g=group_of(t); rest=re.sub(r'^(?:add|create|new)\s+(?:(?:a|an|new)\s+)*','',t,flags=re.I)
        a=None; m=re.search(r'\s+(?:with|allocate|allocation(?: of)?|of)\s+'+M+r'$',rest,re.I)
        if m: a=amount(m[1]); rest=rest[:m.start()]
        named=re.search(r'\b(?:called|named)\s+(.+)',rest,re.I)
        if named: rest=named[1]
        rest=re.sub(r'\b(?:expense|investment)\b',' ',rest,flags=re.I)
        rest=re.sub(r'\b(?:category|called|named|under)\b',' ',rest,flags=re.I)
        name=' '.join(rest.split()).strip(' \"\'')
        if len(name)>80 or re.search(r'\d',name): return C()
        return Intent(action='create',category_name=name,group=g,amount=a)
    m=re.fullmatch(r'(increase|reduce|decrease) (.+?) allocation by '+M,t,re.I)
    if m:
        cid=matchcat(m[2],cats,exact=True)
        return Intent(action='increase' if m[1].lower()=='increase' else 'reduce',category_id=cid,amount=amount(m[3])) if cid else C()
    m=re.fullmatch(r'(?:move|transfer) '+M+r' from (.+?) to (.+)',t,re.I)
    if m:
        src=matchcat(m[2],cats,exact=True); dst=matchcat(m[3],cats,exact=True)
        return Intent(action='transfer',from_id=src,category_id=dst,amount=amount(m[1])) if src and dst and src!=dst else C()
    # Edits select the actual old record in the existing UI; never choose a record ID here.
    m=re.fullmatch(r'(?:change|edit|correct) (?:my )?(?:(last|latest) )?(.+?) to '+M,t,re.I)
    if m:
        q=m[2]; g=group_of(q); inc=bool(re.search(r'\b(?:salary|income|bonus|freelance)\b',q,re.I)); q=re.sub(r'\b(?:expense|transaction|income|investment)\b','',q,flags=re.I).strip()
        if not q and not m[1]: return C()
        return Intent(action='edit_income' if inc else 'edit_transaction',query=q[:120],group=g if not inc else None,latest=bool(m[1]),amount=amount(m[3]))
    m=re.fullmatch(r'(?:undo|reverse|delete) (?:my )?(?:(last|latest) )?(.+)',t,re.I)
    if m:
        q=m[2]; g=group_of(q); inc=bool(re.search(r'\b(?:salary|income|bonus|freelance)\b',q,re.I)); q=re.sub(r'\b(?:expense|transaction|income|investment)\b','',q,flags=re.I).strip()
        if not q and not m[1]: return C()
        return Intent(action='reverse_income' if inc else 'reverse_transaction',query=q[:120],group=g if not inc else None,latest=bool(m[1]))
    # Income date is explicit; use IST for relative dates.
    today=datetime.now(ZoneInfo('Asia/Kolkata')).date()
    d=None; body=t
    m=re.search(r'\s+(?:on\s+)?(today|yesterday|\d{4}-\d{2}-\d{2})$',body,re.I)
    if m:
        ds=m[1].lower(); d=(today if ds=='today' else today-timedelta(days=1) if ds=='yesterday' else date.fromisoformat(ds)).isoformat(); body=body[:m.start()]
    m=re.fullmatch(r'(?:received|got|earned|add income) (.+?) (?:of )?'+M,body,re.I)
    if m and not re.search(r'\d|[?;]|\b(?:and|or)\b',m[1],re.I): return Intent(action='income',source=m[1][:120],amount=amount(m[2]),received_on=d)
    m=re.fullmatch(r'(?:received|got|earned) '+M+r' (?:from|as) (.+)',body,re.I)
    if m and not re.search(r'\d|[?;]|\b(?:and|or)\b',m[2],re.I): return Intent(action='income',source=m[2][:120],amount=amount(m[1]),received_on=d)
    # Only complete an earlier income request when the next message supplies just a date.
    if previous and re.fullmatch(r'(?:today|yesterday|\d{4}-\d{2}-\d{2})',t,re.I):
        p=parse(previous,cats)
        if p.action=='income' and not p.received_on: return parse(previous+' '+t,cats)
        return C()
    if d: return C() # transaction dates are not supported by existing write API
    # Explicit recording phrases, or a simple description followed by an amount.
    m=re.fullmatch(r'(?:invested|invest) '+M+r' (?:in|into) (.+)',t,re.I)
    if m:
        desc=m[2]
        if re.search(r'\d|[?;]|\b(?:and|or|transfer|allocate|move)\b',desc,re.I): return C()
        return Intent(action='investment',amount=amount(m[1]),description=desc,category_id=matchcat(desc,cats,'Investment'),category_name=suggestion(desc))
    m=re.fullmatch(r'(?:spent|paid) '+M+r' (?:on|for|at) (.+)',t,re.I)
    if m:
        desc=m[2]
        if re.search(r'\d|[?;]|\b(?:and|or|transfer|allocate|move)\b',desc,re.I): return C()
        return Intent(action='expense',amount=amount(m[1]),description=desc,category_id=matchcat(desc,cats,'Expense'),category_name=suggestion(desc))
    m=re.fullmatch(r'(.+?) '+M,t,re.I)
    if m:
        desc=m[1].strip(); explicit=re.match(r'^(?:expense|spent|paid|investment|invested|invest)\s+',desc,re.I)
        g='Investment' if explicit and explicit[0].lower().startswith('invest') else 'Expense'
        if explicit: desc=desc[explicit.end():].strip()
        # Don't reinterpret unsupported management, questions, mixed requests or quantities as expenses.
        if not desc or re.search(r'\d|[?=+;]|\b(?:add|create|allocate|allocation|transfer|move|change|edit|delete|reverse|undo|reduce|increase|decrease|received|salary|income|earned|got|balance|show|search|find|how|what|and|or|investment|invest|expense|can|want|need|budget|spend|pay|save|cost|price|available|remaining|forcast|forecast)\b',desc,re.I): return C()
        if len(re.findall(r'\b\w+\b',desc))>8: return C()
        return Intent(action=g.lower(),amount=amount(m[2]),description=desc,category_id=matchcat(desc,cats,g),category_name=suggestion(desc))
    return C()

async def interpret(text,categories,previous=None):
    try: return parse(text,categories,previous)
    except (ValueError,ArithmeticError): return Intent(action='clarify')
