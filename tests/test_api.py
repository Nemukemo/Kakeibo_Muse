import base64
import os
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from app.ledger import Store,today
# Test state is isolated from any real data.
TMP=tempfile.TemporaryDirectory()
os.environ["KAKEIBO_DB"]=str(Path(TMP.name)/"api.sqlite3")
from app import main
class APITest(unittest.TestCase):
    def setUp(self):
        main.store=Store(Path(TMP.name)/(str(uuid4())+".sqlite3"))
        self.client=TestClient(main.app,base_url="http://127.0.0.1:8000")
    def post(self,a,**p):
        return self.client.post("/api/action/"+a,json={**p,"request_id":str(uuid4())})
    def test_health_and_static(self):
        self.assertEqual(self.client.get("/api/health").json(),{"status":"ok"})
        self.assertIn("Muse",self.client.get("/").text)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)
    def test_host_origin(self):
        self.assertEqual(self.client.get("/api/state",headers={"Host":"evil.example"}).status_code,403)
        self.assertEqual(self.client.post("/api/action/add_account",headers={"Origin":"https://evil.example"},json={}).status_code,403)
        self.assertEqual(self.client.post("/api/action/add_account",data={"name":"test"}).status_code,415)
    def test_chat_is_draft(self):
        r=self.client.post("/api/chat/draft",json={"text":"コンビニで５５０円、PayPay"})
        self.assertEqual(r.status_code,200);d=r.json();self.assertEqual(d["amount"],550);self.assertTrue(d["requires_confirmation"]);self.assertEqual(d["account"],"paypay")
        self.assertEqual(len(self.client.get("/api/state").json()["transactions"]),0)
    def test_plan_workflow(self):
        self.assertEqual(self.post("setup_account",id="cash",amount=20000,date=today().isoformat()).status_code,200)
        r=self.post("add_plan",title="予定",amount=5000,account="cash",due_on=today().isoformat())
        self.assertEqual(r.status_code,200);pid=r.json()["id"]
        s=self.client.get("/api/state").json()["summary"];self.assertEqual(s["current_assets"],20000);self.assertEqual(s["planned"],5000);self.assertEqual(s["monthly_expense"],0)
        r=self.post("settle_plan",id=pid,date=today().isoformat());self.assertEqual(r.status_code,200)
        s=self.client.get("/api/state").json()["summary"];self.assertEqual(s["current_assets"],15000);self.assertEqual(s["planned"],0);self.assertEqual(s["monthly_expense"],5000)
    def test_export_and_invalid_photo(self):
        self.assertEqual(self.client.get("/api/export.json").status_code,200)
        self.assertIn("description", self.client.get("/api/export.csv").text)
        r=self.client.post("/api/receipt/draft",json={"image":base64.b64encode(b"not an image").decode()})
        self.assertEqual(r.status_code,400)
if __name__=="__main__":unittest.main()
