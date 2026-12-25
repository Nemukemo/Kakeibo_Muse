import datetime as dt
import tempfile
import unittest
from pathlib import Path
from app.ledger import Store,today,uid
class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"test.sqlite3")
        self.day=today().isoformat()
        for i,n in (("shinkin",70000),("yucho",30000),("cash",8000),("paypay",12000)):
            self.action("setup_account",id=i,amount=n,date=self.day)
        self.card=self.action("add_card",name="テストカード",settlement_account="shinkin",opening_unpaid=18000,date=self.day)["id"]
    def tearDown(self):self.tmp.cleanup()
    def action(self,a,**p):return self.store.do(a,p,uid())
    def summary(self):return self.store.view()["summary"]
    def expense(self,amount=500,**kw):
        return self.action("transaction",**({"kind":"expense","date":self.day,"amount":amount,"account":"cash","description":"テスト"}|kw))
    def test_balances(self):
        s=self.summary();self.assertEqual(s["current_assets"],120000);self.assertEqual(s["net_assets"],102000)
        self.expense(550);s=self.summary();self.assertEqual(s["account_balances"]["cash"],7450);self.assertEqual(s["monthly_expense"],550)
    def test_transfer(self):
        self.action("transaction",kind="transfer",amount=3000,date=self.day,description="PayPayチャージ",account="shinkin",to_account="paypay")
        s=self.summary();self.assertEqual(s["current_assets"],120000);self.assertEqual(s["monthly_expense"],0);self.assertEqual(s["account_balances"]["paypay"],15000)
    def test_card_purchase_and_repayment(self):
        self.expense(5000,account=None,card=self.card)
        s=self.summary();self.assertEqual(s["card_unpaid"],23000);self.assertEqual(s["current_assets"],120000);self.assertEqual(s["monthly_expense"],5000)
        self.action("transaction",kind="repayment",date=self.day,amount=5000,account="shinkin",card=self.card,description="カード引落")
        n=self.summary();self.assertEqual(n["net_assets"],s["net_assets"]);self.assertEqual(n["monthly_expense"],5000)
    def test_plan_not_expense(self):
        p=self.action("add_plan",title="旅行",amount=5000,account="shinkin",due_on=self.day)["id"]
        s=self.summary();self.assertEqual(s["current_assets"],120000);self.assertEqual(s["monthly_expense"],0);self.assertEqual(s["planned"],5000)
        self.action("settle_plan",id=p,date=self.day,amount=5000)
        n=self.summary();self.assertEqual(n["available"],s["available"]);self.assertEqual(n["planned"],0);self.assertEqual(n["monthly_expense"],5000)
        with self.assertRaises(ValueError):self.action("settle_plan",id=p,date=self.day)
    def test_idempotency_duplicate(self):
        p={"kind":"expense","date":self.day,"amount":100,"account":"cash","description":"テスト"}
        a=self.store.do("transaction",p,"same");b=self.store.do("transaction",p,"same");self.assertEqual(a,b)
        with self.assertRaises(ValueError):self.store.do("transaction",p|{"amount":101},"same")
        with self.assertRaises(ValueError):self.store.do("transaction",p,"other")
        self.assertEqual(self.summary()["monthly_expense"],100)
    def test_subscriptions(self):
        for i,n in enumerate((2000,1000,3000)):
            due=(today()+dt.timedelta(days=i+1)).isoformat()
            self.action("add_subscription",name=str(i),amount=n,months=1,next_due_on=due,account="shinkin")
        due=(today()+dt.timedelta(days=4)).isoformat()
        self.action("add_plan",title="旅行",amount=15000,due_on=due,account="cash")
        for _ in range(3):self.assertEqual(self.summary()["available"],81000)
        self.assertTrue(any(w.get("shortage")==7000 for w in self.summary()["warnings"]))
    def test_refund(self):
        tid=self.expense(500)["id"];self.action("transaction",kind="refund",amount=200,date=self.day,description="返金",account="cash",linked_transaction=tid)
        s=self.summary();self.assertEqual(s["monthly_expense"],300);self.assertEqual(s["account_balances"]["cash"],7700)
        with self.assertRaises(ValueError):self.action("transaction",kind="refund",amount=400,date=self.day,description="返金2",account="cash",linked_transaction=tid)
    def test_edit_void_recover_plan(self):
        p=self.action("add_plan",title="旅行",amount=5000,account="shinkin",due_on=self.day)["id"]
        tid=self.action("settle_plan",id=p,date=self.day)["transaction_id"]
        self.action("edit_transaction",id=tid,kind="expense",date=self.day,amount=4000,description="旅行",account="shinkin")
        self.assertEqual(self.summary()["monthly_expense"],4000)
        self.action("void_transaction",id=tid,reason="誤記録")
        s=self.summary();self.assertEqual(s["monthly_expense"],0);self.assertEqual(s["planned"],5000)
    def test_future_and_integer(self):
        with self.assertRaises(ValueError):self.expense(100,date=(today()+dt.timedelta(days=1)).isoformat())
        with self.assertRaises(ValueError):self.expense(0.5)
        self.assertEqual(self.summary()["current_assets"],120000)
    def test_persistence(self):
        self.expense(100)
        reopen=Store(self.store.path);self.assertEqual(reopen.view()["summary"]["monthly_expense"],100)
if __name__=="__main__":unittest.main()
