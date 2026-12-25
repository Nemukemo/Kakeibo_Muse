"""Local-only REST API & responsive web UI; no Muse platform access assumed."""
import csv,io,os,re
from datetime import date
from pathlib import Path
from fastapi import Body,FastAPI,HTTPException,Request
from fastapi.responses import FileResponse,JSONResponse,Response
from fastapi.staticfiles import StaticFiles
from .ledger import Store,today,uid

ROOT=Path(__file__).parent
store=Store(os.environ.get("KAKEIBO_DB","data/ledger.sqlite3"))
app=FastAPI(title="Muse Kakeibo",docs_url=None,redoc_url=None,openapi_url=None)
@app.middleware("http")
async def local_only(request:Request,call_next):
    # Only loopback server by default. Reject foreign host and browser-origin mutations.
    host=request.headers.get("host","").split(":")[0]
    if host not in ("127.0.0.1","localhost"):
        return JSONResponse({"detail":"Local access only"},status_code=403)
    origin=request.headers.get("origin")
    if origin and origin not in (f"http://{request.headers.get('host')}",f"https://{request.headers.get('host')}"):
        return JSONResponse({"detail":"Unexpected origin"},status_code=403)
    if request.method not in ("GET","HEAD") and not request.headers.get("content-type","").startswith("application/json"):
        return JSONResponse({"detail":"JSON required"},status_code=415)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    return response
@app.exception_handler(ValueError)
async def invalid(request,exc):return JSONResponse({"detail":str(exc)},status_code=400)
@app.get("/",include_in_schema=False)
def root():return FileResponse(ROOT/"static/index.html")
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
@app.get("/api/health")
def health():return {"status":"ok"}
@app.get("/api/state")
def state(until:str|None=None,month:str|None=None):return store.view(until,month)
@app.post("/api/action/{action}")
def operation(action:str,payload:dict=Body(...)):
    p=payload.copy()
    request_id=p.pop("request_id",None)
    if not request_id:raise ValueError("request_idが必要です")
    return store.do(action,p,request_id)
@app.post("/api/chat/draft")
def chat_draft(payload:dict=Body(...)):
    text=payload.get("text","")
    if not isinstance(text,str) or not text.strip() or len(text)>2000:raise ValueError("入力を確認してください")
    # Only draft. The user reviews all fields. No guessing or automatic writes.
    amounts=re.findall(r'([0-9０-９][0-9０-９,，]*)\s*円',text)
    amount=int(amounts[0].translate(str.maketrans("０１２３４５６７８９，","0123456789,")).replace(",","")) if len(amounts)==1 else None
    candidates=[a for a,terms in [("cash",("現金","手持ち")),("paypay",("paypay","ペイペイ")),("shinkin",("信金",)),("yucho",("ゆうちょ",))] if any(k in text.lower() for k in terms)]
    if "クレカ" in text or "クレジット" in text or "チャージ" in text or "振替" in text:candidates=[]
    category="食費" if any(k in text for k in ("コンビニ","昼食","夕食","ランチ","弁当")) else "その他"
    return {"kind":"expense","date":today().isoformat(),"amount":amount,"account":candidates[0] if len(candidates)==1 else None,"description":text[:120],"category":category,"source":"chat","requires_confirmation":True}
@app.get("/api/export.json")
def export_json():
    return Response(__import__("json").dumps(store.export(),ensure_ascii=False,indent=2),media_type="application/json",headers={"Content-Disposition":"attachment; filename=ledger.json"})
@app.get("/api/export.csv")
def export_csv():
    out=io.StringIO();w=csv.writer(out)
    cols=["id","date","kind","amount","description","category","account","to_account","card","source","memo","void"]
    w.writerow(cols)
    def sanitize(x):
        return "'"+x if isinstance(x,str) and x.startswith(("=","+","-","@","\t","\r","\n")) else x
    for t in store.export()["transactions"]:w.writerow([sanitize(t.get(c,"")) for c in cols])
    return Response("\ufeff"+out.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=transactions.csv"})
@app.post("/api/receipt/draft")
def receipt_draft(payload:dict=Body(...)):
    """Optional local OCR; image bytes never written to persistent storage."""
    import base64,binascii,subprocess,shutil
    from PIL import Image,UnidentifiedImageError
    data=payload.get("image","")
    if not isinstance(data,str) or len(data)>7_000_000:raise ValueError("画像は5MB以内を指定してください")
    try:raw=base64.b64decode(data,validate=True)
    except (ValueError,binascii.Error):raise ValueError("画像形式が不正です")
    if not (raw.startswith(b"\x89PNG\r\n\x1a\n") or raw.startswith(b"\xff\xd8\xff")):
        raise ValueError("PNGまたはJPEGを指定してください")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.width*im.height>16_000_000:raise ValueError("画像が大きすぎます。1600万画素以内にしてください")
            im.verify()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError):raise ValueError("画像を読み取れません")
    if not shutil.which("tesseract"):
        return {"text":"","amount_candidates":[],"warning":"OCR未導入。画像を見て手入力してください","requires_confirmation":True}
    try:
        langs=subprocess.run(["tesseract","--list-langs"],capture_output=True,text=True,timeout=5).stdout.splitlines()
        lang="jpn+eng" if "jpn" in langs and "eng" in langs else "jpn" if "jpn" in langs else "eng"
        result=subprocess.run(["tesseract","stdin","stdout","-l",lang],input=raw,capture_output=True,timeout=25)
        if result.returncode:raise ValueError("OCRに失敗しました。手入力してください")
        text=result.stdout.decode("utf-8",errors="replace")[:10000]
        values=[]
        for line in text.splitlines():
            if re.search(r'(合計|総額|TOTAL|total|お支払)',line):
                for v in re.findall(r'[¥￥]?\s*([0-9][0-9,]*)',line):
                    if 0<int(v.replace(',',''))<=100_000_000_000:values.append(int(v.replace(',','')))
        return {"text":text,"amount_candidates":sorted(set(values)),"warning":None if "jpn" in langs else "日本語OCR未導入。読み取り結果の精度は未保証です","requires_confirmation":True}
    except subprocess.TimeoutExpired: return {"text":"","amount_candidates":[],"warning":"OCRタイムアウト。手入力してください","requires_confirmation":True}
