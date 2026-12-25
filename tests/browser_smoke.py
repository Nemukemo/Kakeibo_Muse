"""Optional local browser integration test. Run against a fresh temporary DB."""
import json,os,urllib.request,uuid
from app.ledger import today
from playwright.sync_api import sync_playwright
base='http://127.0.0.1:8000'
def request(path,p=None):
    r=urllib.request.Request(base+path,data=json.dumps(p).encode() if p is not None else None,headers={'Content-Type':'application/json'} if p is not None else {})
    with urllib.request.urlopen(r) as resp:return json.load(resp)
for a,n in [('shinkin',70000),('yucho',30000),('cash',8000),('paypay',12000)]:
    request('/api/action/setup_account',{'request_id':str(uuid.uuid4()),'id':a,'amount':n,'date':today().isoformat()})
assert request('/api/state')['summary']['current_assets']==120000
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path=os.environ.get("CHROMIUM","/usr/bin/chromium"),args=['--no-sandbox'])
    page=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
    errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto(base);page.get_by_text('使える見込額',exact=False).wait_for()
    print('Home',page.locator('.hero .big').inner_text(),page.evaluate("document.documentElement.scrollWidth"))
    page.locator('nav button[data-view=add]').click();page.locator('[name=amount]').fill('550')
    page.locator('[name=description]').fill('コンビニ')
    page.locator('[name=account]').select_option('paypay')
    page.locator('[name=category]').select_option('食費')
    page.get_by_role('button',name='記録を確定').click();page.get_by_role('heading',name='実績明細').wait_for()
    print('ledger',page.locator('.hero .big').inner_text())
    page.locator('nav button[data-view=plans]').click();page.locator('#addplan').click();page.locator('dialog [name=title]').fill('旅行');page.locator('dialog [name=amount]').fill('5000');page.locator('dialog [name=account]').select_option('shinkin');page.locator('dialog').get_by_role('button',name='保存').click()
    page.get_by_text('旅行',exact=True).wait_for();print('Plan',page.locator('.hero .big').inner_text())
    page.get_by_role('button',name='支払確定').click();page.locator('dialog').get_by_role('button',name='保存').click();page.get_by_text('支払済',exact=False).wait_for()
    page.locator('nav button[data-view=home]').click();page.get_by_text('使える見込額',exact=False).wait_for()
    print('after',page.locator('.hero .big').inner_text(), 'width',page.evaluate("document.documentElement.scrollWidth"),'errors',errors)
    assert page.locator('.hero .big').inner_text()=='¥114,450'
    assert page.evaluate("document.documentElement.scrollWidth")==390
    assert not errors
    if os.environ.get("SMOKE_SCREENSHOT"):page.screenshot(path=os.environ["SMOKE_SCREENSHOT"],full_page=True)
    browser.close()
