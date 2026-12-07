"""Local SQL-logic tests with a SQLite adapter, not a PostgreSQL integration test."""
import sqlite3, sys, types, unittest
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

class Adapter:
    def __init__(self):
        self.db=sqlite3.connect(':memory:',detect_types=sqlite3.PARSE_DECLTYPES)
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE categories(id INTEGER PRIMARY KEY, name TEXT, group_name TEXT, allocated INTEGER); CREATE TABLE transactions(id INTEGER PRIMARY KEY, category_id INTEGER, amount INTEGER, description TEXT); CREATE TABLE income(id INTEGER PRIMARY KEY, amount INTEGER, source TEXT, received_on DATE); CREATE TABLE ai_receipts(nonce TEXT PRIMARY KEY); INSERT INTO income VALUES(1,9000000,'Salary','2026-12-07'); INSERT INTO categories VALUES(1,'Entertainment','Expense',400000); INSERT INTO transactions VALUES(1,1,50000,'Movie ticket');''')
    def execute(self,sql,args=()):
        if 'pg_advisory_xact_lock' in sql: return None
        if 'row_security_active' in sql: return SimpleNamespace(fetchone=lambda:{'active':True})
        return self.db.execute(sql.replace('::bigint','').replace('%s','?'),args)
    @contextmanager
    def connect(self):
        with self.db: yield self

fake=types.ModuleType('database_postgres'); sys.modules['database_postgres']=fake
import budget_actions

class Tests(unittest.TestCase):
    def setUp(self): self.a=Adapter(); fake.connect=self.a.connect
    def run_action(self,p):
        p['expected']=budget_actions.apply(p); return budget_actions.apply(p,True)
    def tx(self): return dict(self.a.execute('SELECT t.id,t.category_id,t.amount,t.description,c.name,c.group_name FROM transactions t JOIN categories c ON c.id=t.category_id WHERE t.id=1').fetchone())
    def test_edit_and_duplicate(self):
        p=dict(action='edit_transaction',rid=1,old=self.tx(),amount=65000,nonce='a'*24)
        self.run_action(p); self.assertEqual(self.tx()['amount'],65000)
        with self.assertRaisesRegex(ValueError,'Already confirmed'): budget_actions.apply(p,True)
    def test_stale_preview_rolls_back_receipt(self):
        p=dict(action='expense',cid=1,group='Expense',amount=5000,description='test',nonce='b'*24)
        p['expected']=budget_actions.apply(p)
        with self.a.db: self.a.execute('UPDATE categories SET allocated=450000 WHERE id=1')
        with self.assertRaisesRegex(ValueError,'Budget changed'): budget_actions.apply(p,True)
        self.assertEqual(self.a.execute('SELECT COUNT(*) n FROM transactions').fetchone()['n'],1)
        self.assertEqual(self.a.execute('SELECT COUNT(*) n FROM ai_receipts').fetchone()['n'],0)
    def test_income_guard(self):
        old=dict(self.a.execute('SELECT id,amount,source,received_on FROM income').fetchone())
        p=dict(action='edit_income',rid=1,old=old,amount=100,nonce='c'*24)
        with self.assertRaisesRegex(ValueError,'allocated'): budget_actions.apply(p)
    def test_reverse(self):
        self.run_action(dict(action='reverse_transaction',rid=1,old=self.tx(),nonce='d'*24))
        self.assertEqual(self.a.execute('SELECT COUNT(*) n FROM transactions').fetchone()['n'],0)
    def test_compound(self):
        self.run_action(dict(action='create_record',group='Expense',name='Travel',amount=20000,allocation=100000,description='Bus',nonce='e'*24))
        self.assertEqual(self.a.execute('SELECT COUNT(*) n FROM transactions').fetchone()['n'],2)
    def test_income_add(self):
        self.run_action(dict(action='income',amount=10000,source='Bonus',date=date(2026,12,7),nonce='f'*24))
        self.assertEqual(self.a.execute('SELECT SUM(amount) n FROM income').fetchone()['n'],9010000)
if __name__=='__main__': unittest.main()
