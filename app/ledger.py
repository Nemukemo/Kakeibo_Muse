"""Integer-JPY ledger. One SQLite transaction serializes each mutation."""
import calendar
import copy
import datetime as dt
import hashlib
import json
import os
import sqlite3
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
def today(): return dt.datetime.now(JST).date()
def now(): return dt.datetime.now(JST).isoformat()
def uid(): return str(uuid.uuid4())
def dates(value):
    try: return dt.date.fromisoformat(value)
    except (ValueError, TypeError): raise ValueError("日付は YYYY-MM-DD で入力してください")
def positive(value):
    if type(value) is not int or not 0 < value <= 100_000_000_000:
        raise ValueError("金額は正の整数円で入力してください")
    return value
def balance_value(value):
    if type(value) is not int or not -100_000_000_000 <= value <= 100_000_000_000:
        raise ValueError("残高は整数円で入力してください")
    return value
def label(value, n=120):
    if not isinstance(value,str) or not value.strip() or len(value)>n: raise ValueError("内容を入力してください")
    return value.strip()
def optional_text(value,n=500):
    if not isinstance(value,str) or len(value)>n: raise ValueError("文字列が長すぎます")
    return value.strip()
def find(rows,id):
    for row in rows:
        if row["id"]==id: return row
    raise ValueError("指定された記録が見つかりません")
def next_date(d, months, day):
    y,m=divmod(d.year*12+d.month-1+months,12)
    return dt.date(y,m+1,min(day,calendar.monthrange(y,m+1)[1]))
def fresh():
    return {"schema":1,"accounts":[{"id":i,"name":n,"type":t,"opening_balance":None,"opening_as_of":None} for i,n,t in [
        ("shinkin","信金","bank"),("yucho","ゆうちょ","bank"),("cash","手持ち","cash"),("paypay","PayPay","wallet")]],
        "cards":[],"transactions":[],"plans":[],"subscriptions":[],"audit":[],"requests":{}}
def totals(s):
    accounts={a["id"]:a["opening_balance"] for a in s["accounts"]}
    cards={c["id"]:c["opening_unpaid"] for c in s["cards"]}
    def add(a,n):
        if a not in accounts or accounts[a] is None:raise ValueError("口座を初期設定してください")
        accounts[a]+=n
    def cardadd(c,n):
        if c not in cards:raise ValueError("カードを設定してください")
        cards[c]+=n
    for t in sorted(s["transactions"],key=lambda x:(x["date"],x["created_at"],x["id"])):
        if t.get("void"):continue
        k,n,a,b,c=t["kind"],t["amount"],t.get("account"),t.get("to_account"),t.get("card")
        if k=="expense":
            if c:cardadd(c,n)
            else:add(a,-n)
        elif k=="income":add(a,n)
        elif k=="transfer":add(a,-n);add(b,n)
        elif k=="repayment":add(a,-n);cardadd(c,-n)
        elif k=="refund":
            if c:cardadd(c,-n)
            else:add(a,n)
        elif k=="adjustment":add(a,n if t.get("direction")=="increase" else -n)
    for amount in cards.values():
        if amount < 0:raise ValueError("カード返済・返金が未払額を超えています")
    return accounts,cards

def ensure_account(s,a,d):
    row=find(s["accounts"],a)
    if row["opening_balance"] is None:raise ValueError(f'{row["name"]} の初期残高を設定してください')
    if d<dates(row["opening_as_of"]):raise ValueError("初期残高の基準日より前の取引は登録できません")
    return row
def ensure_card(s,c,d):
    row=find(s["cards"],c)
    if d<dates(row["opening_as_of"]):raise ValueError("カード基準日より前の取引は登録できません")
    return row
def make_tx(s,p,allow_duplicate=False,ignore_id=None):
    k=p.get("kind")
    if k not in {"expense","income","transfer","repayment","refund","adjustment"}:raise ValueError("取引種別が不正です")
    n=positive(p.get("amount")); d=dates(p.get("date"))
    if d>today():raise ValueError("未来の支出は出費予定へ登録してください")
    a,b,c=p.get("account") or None,p.get("to_account") or None,p.get("card") or None
    if k in ("expense","refund"):
        if bool(a)==bool(c):raise ValueError("支払口座またはカードを1つ指定してください")
        if a:ensure_account(s,a,d)
        if c:ensure_card(s,c,d)
        b=None
    elif k in ("income","adjustment"):
        ensure_account(s,a,d);b=c=None
    elif k=="transfer":
        ensure_account(s,a,d);ensure_account(s,b,d)
        if a==b:raise ValueError("同じ口座には振替できません")
        c=None
    else:
        ensure_account(s,a,d);cr=ensure_card(s,c,d);b=None
        if cr["settlement_account"]!=a:raise ValueError("カードの引落口座を指定してください")
    desc=label(p.get("description"));category=label(p.get("category","その他"),40)
    source=p.get("source","web")
    if source not in ("web","chat","image","api","plan"):raise ValueError("入力経路が不正です")
    direction=p.get("direction","increase")
    if k=="adjustment" and direction not in ("increase","decrease"):raise ValueError("調整方向が不正です")
    original=p.get("linked_transaction")
    if k=="refund":
        orig=find(s["transactions"],original)
        if orig.get("void") or orig["kind"]!="expense" or orig.get("account")!=a or orig.get("card")!=c:
            raise ValueError("元の出費と同じ決済方法を選択してください")
        if d<dates(orig["date"]):raise ValueError("返金日が購入日より前です")
        already=sum(t["amount"] for t in s["transactions"] if t["kind"]=="refund" and t.get("linked_transaction")==original and not t.get("void") and t["id"]!=ignore_id)
        if n+already>orig["amount"]:raise ValueError("返金額が購入金額を超えています")
        category=orig["category"]
    else:original=None
    t={"id":uid(),"kind":k,"date":d.isoformat(),"amount":n,"description":desc,"category":category,
       "account":a,"to_account":b,"card":c,"direction":direction,"linked_transaction":original,
       "source":source,"memo":optional_text(p.get("memo","")),"created_at":now(),"void":False}
    if not allow_duplicate and any(not o.get("void") and o["id"]!=ignore_id and all(o.get(key)==t.get(key) for key in ("kind","date","amount","description","account","to_account","card")) for o in s["transactions"]):
        raise ValueError("同じ内容の記録があります。確認してから重複許可を選んでください")
    return t
def plan_row(s,p,subscription_id=None,occurrence_key=None):
    due=dates(p.get("due_on"));a=p.get("account") or None;c=p.get("card") or None
    if bool(a)==bool(c):raise ValueError("予定の口座またはカードを1つ指定してください")
    if a:find(s["accounts"],a)
    if c:find(s["cards"],c)
    return {"id":uid(),"title":label(p.get("title")),"amount":positive(p.get("amount")),"due_on":due.isoformat(),
            "account":a,"card":c,"category":label(p.get("category","その他"),40),"memo":optional_text(p.get("memo","")),
            "subscription_id":subscription_id,"occurrence_key":occurrence_key,"state":"pending","linked_transaction":None}
def generate(s,end):
    for sub in s["subscriptions"]:
        if sub["status"] not in ("active","ending"):continue
        start=dates(sub["next_due_on"])
        if start>end:continue
        i=0
        due=start
        while due<=end and i<200:
            if sub.get("end_on") and due>=dates(sub["end_on"]):break
            key=f'{sub["id"]}:{due.isoformat()}'
            if not any(p.get("occurrence_key")==key for p in s["plans"]):
                s["plans"].append(plan_row(s,{"title":sub["name"],"amount":sub["amount"],"due_on":due.isoformat(),
                    "account":sub["account"],"card":sub["card"],"category":"サブスク"},sub["id"],key))
            if not sub["auto_renew"]:break
            i+=1;due=next_date(start,i*sub["months"],sub["anchor_day"])
def compute(s,until=None,month=None):
    until=dates(until) if until else today()+dt.timedelta(days=30)
    month=month or today().strftime("%Y-%m")
    try: dt.date.fromisoformat(month+"-01")
    except ValueError:raise ValueError("月をYYYY-MMで指定してください")
    if until<today() or until>today()+dt.timedelta(days=366):raise ValueError("見込期間は今日から366日以内")
    a,c=totals(s)
    plans=[p for p in s["plans"] if p["state"]=="pending" and dates(p["due_on"])<=until]
    assets=sum(x for x in a.values() if x is not None)
    unpaid=sum(c.values());planned=sum(p["amount"] for p in plans)
    exp=inc=0
    for t in s["transactions"]:
        if not t["void"] and t["date"].startswith(month):
            if t["kind"]=="expense":exp+=t["amount"]
            if t["kind"]=="refund":exp-=t["amount"]
            if t["kind"]=="income":inc+=t["amount"]
    forecast=dict(a);warnings=[]
    events=[]
    for p in plans:
        if p["account"]:events.append((p["due_on"],p["account"],p["amount"],p["title"]))
        elif p["card"]:warnings.append({"title":p["title"],"message":"カード引落日は未確定。使える見込額には控除済み"})
    for card in s["cards"]:
        if c[card["id"]]>0 and card.get("next_payment_on") and dates(card["next_payment_on"])<=until:
            events.append((card["next_payment_on"],card["settlement_account"],c[card["id"]],card["name"]+"（未払全額の暫定引落）"))
        elif c[card["id"]]>0 and not card.get("next_payment_on"):
            warnings.append({"title":card["name"],"message":"引落日未設定。残高不足見込は未確定"})
    for date,account,amount,title in sorted(events):
        if forecast[account] is None:continue
        forecast[account]-=amount
        if forecast[account]<0:warnings.append({"title":title,"account":account,"date":date,"shortage":-forecast[account]})
    return {"current_assets":assets,"card_unpaid":unpaid,"net_assets":assets-unpaid,"planned":planned,"available":assets-unpaid-planned,
            "provisional":any(v is None for v in a.values()),"account_balances":a,"card_balances":c,"forecast_balances":forecast,
            "monthly_expense":exp,"monthly_income":inc,"month":month,"until":until.isoformat(),"warnings":warnings}

class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with self.connect() as con:
            con.execute("CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            con.execute("INSERT OR IGNORE INTO ledger VALUES(1,?)",(json.dumps(fresh(),ensure_ascii=False),))
        os.chmod(self.path,0o600)
    def connect(self):
        con=sqlite3.connect(self.path,timeout=10)
        return con
    def load(self,con):return json.loads(con.execute("SELECT data FROM ledger WHERE id=1").fetchone()[0])
    def save(self,con,s):con.execute("UPDATE ledger SET data=? WHERE id=1",(json.dumps(s,ensure_ascii=False),))
    def view(self,until=None,month=None):
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE");s=self.load(con)
            end=dates(until) if until else today()+dt.timedelta(days=30)
            if end>today()+dt.timedelta(days=366) or end<today():raise ValueError("見込期間が範囲外です")
            generate(s,end);summary=compute(s,end.isoformat(),month);self.save(con,s)
            return {"accounts":s["accounts"],"cards":s["cards"],"transactions":s["transactions"],"plans":s["plans"],
                    "subscriptions":s["subscriptions"],"summary":summary}
    def export(self):
        with self.connect() as con:return self.load(con)
    def do(self,action,p,request_id):
        request_id=label(request_id,150);finger=hashlib.sha256(json.dumps([action,p],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE");s=self.load(con)
            if request_id in s["requests"]:
                record=s["requests"][request_id]
                if record["fingerprint"]!=finger:raise ValueError("同じ依頼IDで異なる内容は登録できません")
                return record["result"]
            before=copy.deepcopy({k:v for k,v in s.items() if k not in ("audit","requests")})
            result=self.mutate(s,action,p)
            totals(s)
            s["audit"].append({"date":now(),"action":action,"request_id":request_id,"before":before,"after":copy.deepcopy({k:v for k,v in s.items() if k not in ("audit","requests")})})
            s["requests"][request_id]={"fingerprint":finger,"result":result}
            self.save(con,s);return result
    def mutate(self,s,action,p):
        if action=="setup_account":
            a=find(s["accounts"],p.get("id"));d=dates(p.get("date"))
            if d>today():raise ValueError("基準日が未来です")
            if a["opening_balance"] is not None:raise ValueError("初期残高済み。残高調整を使用してください")
            a["opening_balance"]=balance_value(p.get("amount"));a["opening_as_of"]=d.isoformat();return {"id":a["id"]}
        if action=="add_account":
            a={"id":uid(),"name":label(p.get("name")),"type":p.get("type","bank"),"opening_balance":None,"opening_as_of":None}
            if a["type"] not in ("bank","cash","wallet"):raise ValueError("口座種別が不正です")
            s["accounts"].append(a);return {"id":a["id"]}
        if action=="add_card":
            d=dates(p.get("date"));a=find(s["accounts"],p.get("settlement_account"))
            n=balance_value(p.get("opening_unpaid",0))
            if n<0 or d>today():raise ValueError("期首未払・基準日を確認してください")
            payment=dates(p["next_payment_on"]).isoformat() if p.get("next_payment_on") else None
            c={"id":uid(),"name":label(p.get("name")),"settlement_account":a["id"],"opening_as_of":d.isoformat(),
               "opening_unpaid":n,"next_payment_on":payment}
            s["cards"].append(c);return {"id":c["id"]}
        if action=="card_payment_date":
            c=find(s["cards"],p.get("id"));c["next_payment_on"]=dates(p["next_payment_on"]).isoformat() if p.get("next_payment_on") else None;return {"id":c["id"]}
        if action=="transaction":
            t=make_tx(s,p,p.get("allow_duplicate") is True);s["transactions"].append(t);return {"id":t["id"]}
        if action=="void_transaction":
            t=find(s["transactions"],p.get("id"))
            if t["void"]:raise ValueError("すでに取消済みです")
            if any(x.get("linked_transaction")==t["id"] and not x["void"] for x in s["transactions"]):raise ValueError("先に関連返金を取消してください")
            t["void"]=True;t["void_reason"]=label(p.get("reason"))
            for plan in s["plans"]:
                if plan["linked_transaction"]==t["id"]:plan["state"]="pending";plan["linked_transaction"]=None
            return {"id":t["id"]}
        if action=="edit_transaction":
            old=find(s["transactions"],p.get("id"))
            if old["void"]:raise ValueError("取消済みです")
            if any(x.get("linked_transaction")==old["id"] and not x["void"] for x in s["transactions"]):raise ValueError("返金済み出費の編集は不可")
            new=make_tx(s,p,p.get("allow_duplicate") is True,old["id"])
            new["id"]=old["id"];new["created_at"]=old["created_at"]
            for plan in s["plans"]:
                if plan["linked_transaction"]==old["id"] and new["kind"]!="expense":raise ValueError("予定消化済み取引は出費のままにしてください")
            s["transactions"][s["transactions"].index(old)]=new;return {"id":new["id"]}
        if action=="add_plan":
            plan=plan_row(s,p);s["plans"].append(plan);return {"id":plan["id"]}
        if action in ("cancel_plan","edit_plan"):
            a=find(s["plans"],p.get("id"))
            if a["state"]!="pending":raise ValueError("未消化の予定だけ変更できます")
            if action=="cancel_plan":a["state"]="cancelled"
            else:
                q=plan_row(s,p,a["subscription_id"],a["occurrence_key"]);q["id"]=a["id"];s["plans"][s["plans"].index(a)]=q
            return {"id":a["id"]}
        if action=="settle_plan":
            a=find(s["plans"],p.get("id"))
            if a["state"]!="pending":raise ValueError("すでに消化または取消済み")
            if p.get("existing_transaction"):
                t=find(s["transactions"],p["existing_transaction"])
                if t["void"] or t["kind"]!="expense" or any(x["linked_transaction"]==t["id"] for x in s["plans"]):raise ValueError("未リンクの確定出費を選んでください")
            else:
                t=make_tx(s,{"kind":"expense","description":a["title"],"amount":p.get("amount",a["amount"]),"date":p.get("date",today().isoformat()),
                  "category":a["category"],"account":a["account"],"card":a["card"],"source":"plan"},p.get("allow_duplicate") is True)
                s["transactions"].append(t)
            a["state"]="paid";a["linked_transaction"]=t["id"];return {"id":a["id"],"transaction_id":t["id"]}
        if action=="add_subscription":
            a=plan_row(s,{"title":p.get("name"),"amount":p.get("amount"),"due_on":p.get("next_due_on"),"account":p.get("account"),"card":p.get("card")})
            m=p.get("months")
            if type(m) is not int or m<1 or m>120:raise ValueError("周期は1〜120か月")
            sub={"id":uid(),"name":a["title"],"amount":a["amount"],"next_due_on":a["due_on"],"account":a["account"],"card":a["card"],
                 "months":m,"anchor_day":dates(a["due_on"]).day,"status":"active","auto_renew":p.get("auto_renew",True) is True,"end_on":None}
            s["subscriptions"].append(sub);generate(s,today()+dt.timedelta(days=30));return {"id":sub["id"]}
        if action=="end_subscription":
            sub=find(s["subscriptions"],p.get("id"));end=dates(p.get("end_on"))
            if end<today():raise ValueError("終了日は今日以降を指定してください")
            sub["status"]="ending";sub["end_on"]=end.isoformat()
            for q in s["plans"]:
                if q["subscription_id"]==sub["id"] and q["state"]=="pending" and dates(q["due_on"])>=end:q["state"]="cancelled"
            return {"id":sub["id"]}
        raise ValueError("未対応の操作です")
