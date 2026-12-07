import unittest
from category_dialog import parse_reply, plan_category

class CategoryTests(unittest.TestCase):
    def setUp(self):
        self.p={'name':'Contingency','original':{'group':'Expense','amount':80000,'description':'Doctor consultation','action':'expense'}}
    def test_natural_reply(self):
        self.assertEqual(parse_reply('investment, allocate 5000'),('Investment',500000))
    def test_currency(self):
        self.assertEqual(parse_reply('allocate ₹5,000.50'),(None,500050))
    def test_group(self):
        self.assertEqual(parse_reply('Expense'),('Expense',None))
    def test_invalid(self):
        for text in ['-5000','0','expense or investment','doctor 5000','5000 and 6000']:
            with self.subTest(text=text), self.assertRaises(ValueError): parse_reply(text)
    def test_conflict(self):
        with self.assertRaises(ValueError): plan_category(self.p,'Investment',500000)
        self.assertEqual(self.p['original']['amount'],80000)
    def test_create_only(self):
        q=plan_category(self.p,'Investment',500000,True)
        self.assertEqual((q['action'],q['amount'],q['allocation']),('create',500000,500000))
        self.assertEqual(self.p['original']['amount'],80000)
    def test_create_record(self):
        q=plan_category(self.p,'Expense',500000)
        self.assertEqual((q['action'],q['amount'],q['description']),('create_record',80000,'Doctor consultation'))
    def test_standalone(self):
        q=plan_category({'name':'Travel'},'Expense',500000)
        self.assertEqual(q['action'],'create')
if __name__=='__main__': unittest.main()
