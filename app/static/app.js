"use strict";
const $=s=>document.querySelector(s), content=$("#content"), dialog=$("#dialog");
let data,view="home",toastTimer,draftUrl=null;
const yen=n=>n==null?"未設定":"¥"+Number(n).toLocaleString("ja-JP");
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const localDay=()=>new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Tokyo",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
const cats=["食費","交通","趣味・コスプレ","日用品","通信","住居","サブスク","その他"];
const names={expense:"出費",income:"収入",transfer:"振替",repayment:"カード返済",refund:"返金",adjustment:"残高調整"};
const stateNames={pending:"予定",paid:"支払済",cancelled:"取消"};
function toast(s){const t=$("#toast");t.textContent=s;t.style.display="block";clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.style.display="none",4000)}
async function api(path,body){let r=await fetch(path,body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});let json=await r.json();if(!r.ok)throw Error(typeof json.detail==="string"?json.detail:"入力内容を確認してください");return json}
async function load(){data=await api("/api/state?month="+encodeURIComponent($("#month").value));render()}
async function act(action,p,requestId){let r=await api("/api/action/"+action,{...p,request_id:requestId||crypto.randomUUID()});await load();toast("保存しました");return r}
const acct=id=>data.accounts.find(a=>a.id===id)?.name||"未設定";
const card=id=>data.cards.find(a=>a.id===id)?.name||"未設定";
const payment=t=>t.card?card(t.card)+"（クレカ）":acct(t.account);
const opts=(items,selected)=>items.map(([v,n])=>'<option value="'+esc(v)+'" '+(v===selected?"selected":"")+'>'+esc(n)+'</option>').join("");
const acctOpts=(selected,blank=true)=>opts([...(blank?[["","選択してください"]]:[]),...data.accounts.map(a=>[a.id,a.name])],selected);
const cardOpts=selected=>opts([["","選択してください"],...data.cards.map(c=>[c.id,c.name])],selected);
const line=(k,v)=>'<div class="row"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>';
const field=(name,title,type="text",value="",extra="")=>'<label>'+esc(title)+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></label>';
const select=(name,title,option)=>'<label>'+esc(title)+'<select name="'+name+'">'+option+'</select></label>';
const primary=(label)=>'<button type="submit" class="primary wide">'+esc(label)+'</button>';
function render(){
  document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("active",x.dataset.view===view));
  const s=data.summary;
  if(view==="home"){
    content.innerHTML='<section class="hero"><small>使える見込額（今後30日） '+(s.provisional?'・ 暫定':'')+'</small><strong class="big">'+yen(s.available)+'</strong>'+line("現在資産",yen(s.current_assets))+line("カード未払","−"+yen(s.card_unpaid))+line("未消化出費予定","−"+yen(s.planned))+'</section>'+
      '<section><div class="titlebar"><h2>口座残高</h2><button data-view="manage">管理</button></div><div class="grid">'+data.accounts.map(a=>'<div class="account"><small>'+esc(a.name)+'</small><strong>'+yen(s.account_balances[a.id])+'</strong></div>').join("")+'</div>'+(s.provisional?'<p class="warning">未設定の口座があります。</p>':'')+'</section>'+
      '<section><h2>今月の実績（確定のみ）</h2>'+line("支出",yen(s.monthly_expense))+line("収入",yen(s.monthly_income))+'<button data-view="ledger">実績を見る</button></section>'+
      '<section><div class="titlebar"><h2>直近の予定</h2><button data-view="plans">すべて</button></div>'+data.plans.filter(x=>x.state==="pending").sort((a,b)=>a.due_on.localeCompare(b.due_on)).slice(0,4).map(p=>line(p.due_on+" "+p.title,yen(p.amount))).join("")+(s.warnings.length?'<p class="warning">確認事項</p>'+s.warnings.map(w=>'<p class="warning">'+esc(w.title)+': '+esc(w.message||acct(w.account)+" "+yen(w.shortage)+"不足見込")+'</p>').join(""):'')+'</section>'+
      '<section class="wide actions"><button class="primary" data-view="add">＋ 記録する</button><button data-view="receipt">画像から記録</button><button data-view="chat">チャット入力</button></section>';
  } else if(view==="ledger"){
    const list=data.transactions.filter(t=>t.date.startsWith(s.month)).sort((a,b)=>b.date.localeCompare(a.date)||b.created_at.localeCompare(a.created_at));
    content.innerHTML='<section class="hero"><small>今月の実績支出</small><strong class="big">'+yen(s.monthly_expense)+'</strong>収入 '+yen(s.monthly_income)+'・振替・返済は実績支出に含めません</section><section class="wide"><div class="titlebar"><h2>実績明細</h2><button data-view="add">＋記録</button></div><label>絞り込み <select id="filter">'+opts([["","すべて"],...Object.entries(names)])+'</select></label><div class="list" id="entries">'+list.map(t=>'<article class="entry" data-kind="'+esc(t.kind)+'"><div class="row"><span><small>'+esc(t.date)+' · '+esc(names[t.kind])+'</small><h3>'+esc(t.description)+'</h3></span><strong>'+yen(t.amount)+'</strong></div><div class="row"><small>'+esc(payment(t))+' · '+esc(t.category)+' · '+(t.void?'取消済':'確定')+'</small>'+(!t.void?'<button data-edit="'+esc(t.id)+'">編集</button><button class="danger" data-void="'+esc(t.id)+'">取消</button>':'')+'</div></article>').join("")+(list.length?'':'<p class="muted">確定取引がありません</p>')+'</div></section>';
    $("#filter").onchange=e=>document.querySelectorAll("#entries .entry").forEach(x=>x.classList.toggle("hidden",!!e.target.value&&x.dataset.kind!==e.target.value));
  } else if(view==="add"||view==="receipt"||view==="chat"){
    content.innerHTML='<section class="wide"><div class="titlebar"><h2>新規記録</h2></div><div class="actions"><button data-view="add">手入力</button><button data-view="receipt">画像</button><button data-view="chat">チャット</button></div>'+
      (view==="chat"?'<form id="chat" class="formgrid"><label class="wide">自然文（例：コンビニで550円、PayPay）<textarea name="text" required></textarea></label>'+primary("入力内容を抽出")+'</form>':view==="receipt"?'<form id="receipt" class="formgrid"><label class="wide">レシート写真（JPEG/PNG、5MB以内）<input type="file" name="photo" accept="image/jpeg,image/png" capture="environment" required></label><img id="preview" class="photo hidden" alt="入力画像">'+primary("読み取り候補を取得")+'</form><p id="ocr-result" class="muted"></p>':'')+'<div id="txform"></div></section>';
    txForm($("#txform"),{date:localDay(),source:view==="chat"?"chat":view==="receipt"?"image":"web"});
    if(view==="chat")bind($("#chat"),async p=>{const draft=await api("/api/chat/draft",p);txForm($("#txform"),draft);toast("下書きです。内容と支払方法を確認してください")});
    if(view==="receipt"){const input=$("#receipt input"),preview=$("#preview");input.onchange=()=>{if(draftUrl)URL.revokeObjectURL(draftUrl);if(input.files[0]){draftUrl=URL.createObjectURL(input.files[0]);preview.src=draftUrl;preview.classList.remove("hidden")}};
      $("#receipt").onsubmit=async e=>{e.preventDefault();const f=input.files[0];if(!f||f.size>5*1024*1024)return toast("5MB以内の画像を指定してください");e.submitter.disabled=true;try{const base=await new Promise((resolve,reject)=>{let r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(f)});const result=await api("/api/receipt/draft",{image:base});$("#ocr-result").textContent=(result.warning||"読み取り候補")+"／"+result.amount_candidates.map(yen).join("、")+"\n"+result.text.slice(0,600);txForm($("#txform"),{date:localDay(),amount:result.amount_candidates.length===1?result.amount_candidates[0]:"",source:"image"});toast("画像の内容を確認してから登録してください")}catch(err){toast(err.message)}finally{e.submitter.disabled=false}}}
  } else if(view==="plans"){
    content.innerHTML='<section class="hero"><small>未消化出費予定（今後30日）</small><strong class="big">'+yen(s.planned)+'</strong>カード未払は別枠 '+yen(s.card_unpaid)+'</section><section class="wide"><div class="titlebar"><h2>出費予定</h2><button id="addplan">＋予定</button></div><div class="list">'+data.plans.slice().sort((a,b)=>a.due_on.localeCompare(b.due_on)).map(p=>'<article class="entry"><div class="row"><span><small>'+esc(p.due_on)+' · '+esc(stateNames[p.state])+'</small><h3>'+esc(p.title)+'</h3></span><strong>'+yen(p.amount)+'</strong></div><div class="row"><small>'+esc(payment(p))+'</small>'+(p.state==="pending"?'<button data-plan="'+esc(p.id)+'">支払確定</button><button data-editplan="'+esc(p.id)+'">編集</button><button data-cancelplan="'+esc(p.id)+'" class="danger">取消</button>':'')+'</div></article>').join("")+(data.plans.length?'':'予定はありません')+'</div><p class="muted">予定の登録だけでは残高も支出実績も変わりません。</p></section>';
    $("#addplan").onclick=()=>planForm({});
  } else if(view==="manage"){
    content.innerHTML='<section><div class="titlebar"><h2>口座</h2><button id="addaccount">＋追加</button></div>'+data.accounts.map(a=>'<div class="row"><span>'+esc(a.name)+'<br><small>'+esc(a.opening_as_of||"基準日未設定")+'</small></span><strong>'+yen(s.account_balances[a.id])+'</strong>'+(a.opening_balance===null?'<button data-setup="'+esc(a.id)+'">初期設定</button>':'<button data-adjust="'+esc(a.id)+'">調整</button>')+'</div>').join("")+'</section>'+
      '<section><div class="titlebar"><h2>カード未払</h2><button id="addcard">＋追加</button></div>'+data.cards.map(c=>'<div class="entry">'+line(c.name,yen(s.card_balances[c.id]))+'<small>引落口座：'+esc(acct(c.settlement_account))+'　次回：'+esc(c.next_payment_on||"未設定")+'</small><button data-carddate="'+esc(c.id)+'">引落日変更</button></div>').join("")+'<p class="muted">未払全額を次回予定日に引き落とす暫定計算。確定請求・締日自動計算は未実装。</p></section>'+
      '<section><div class="titlebar"><h2>サブスク</h2><button id="addsub">＋追加</button></div>'+data.subscriptions.map(c=>'<article class="entry">'+line(c.name,yen(c.amount)+" / "+c.months+"か月")+'<small>開始 '+esc(c.next_due_on)+' · '+esc(payment(c))+' · '+esc(c.status)+'</small><button data-endsub="'+esc(c.id)+'">終了日を設定</button></article>').join("")+'<p class="muted">請求は予定へ生成。実際の支払を確認するまで実績にはなりません。</p></section>'+
      '<section><h2>エクスポート</h2><p class="muted">本人専用の保存先で管理してください。認証情報を保存しないでください。</p><div class="actions"><a href="/api/export.json" download>JSON保存</a><a href="/api/export.csv" download>CSV保存</a></div></section>';
    $("#addaccount").onclick=()=>modal("口座追加",field("name","名称","text","","required")+select("type","口座種別",opts([["bank","銀行"],["cash","現金"],["wallet","電子マネー"]])),"add_account");
    $("#addcard").onclick=()=>modal("カード追加",field("name","カード名","text","","required")+select("settlement_account","引落口座",acctOpts())+field("opening_unpaid","期首未払","number",0,'min="0" required')+field("date","基準日","date",localDay(),"required")+field("next_payment_on","次回引落日（任意）","date"),"add_card",p=>({...p,opening_unpaid:Number(p.opening_unpaid)}));
    $("#addsub").onclick=()=>modal("サブスク登録",field("name","サービス名","text","","required")+field("amount","料金","number","","required min=1")+field("months","周期（か月）","number",1,"required min=1 max=120")+field("next_due_on","初回・次回請求日","date",localDay(),"required")+select("account","支払口座",acctOpts())+select("card","またはカード",cardOpts())+'<label><input type="checkbox" name="auto_renew" checked>自動更新</label>',"add_subscription",p=>({...p,amount:Number(p.amount),months:Number(p.months),auto_renew:p.auto_renew==="on"}));
  }
}
function toView(v){if(draftUrl){URL.revokeObjectURL(draftUrl);draftUrl=null}view=v;render();window.scrollTo(0,0)}
function bind(form,fn){let busy=false;let requestId=crypto.randomUUID();form.onsubmit=async e=>{e.preventDefault();if(busy)return;busy=true;let p=Object.fromEntries(new FormData(form));let b=e.submitter;if(b)b.disabled=true;try{await fn(p,requestId);requestId=crypto.randomUUID()}catch(err){toast(err.message)}finally{busy=false;if(b)b.disabled=false}}}
function txForm(container,draft={},editId=null){
  const kinds=Object.entries(names);const kind=draft.kind||"expense";
  container.innerHTML='<form class="formgrid" id="tx">'+select("kind","取引種別",opts(kinds,kind))+field("date","利用日","date",draft.date||localDay(),"required")+field("amount","金額（円）","number",draft.amount??"","required min=1 step=1")+field("description","内容","text",draft.description||"","required maxlength=120")+select("category","カテゴリ",opts(cats.map(x=>[x,x]),draft.category||"その他"))+select("account","支払・入金口座",acctOpts(draft.account))+select("card","またはカード",cardOpts(draft.card))+select("to_account","振替先",acctOpts(draft.to_account))+select("direction","残高調整の方向",opts([["increase","入金・増加"],["decrease","減少"]],draft.direction))+select("linked_transaction","元の出費（返金時）",opts([["","選択"],...data.transactions.filter(t=>t.kind==="expense"&&!t.void).map(t=>[t.id,t.date+" "+t.description+" "+yen(t.amount)])],draft.linked_transaction))+field("memo","メモ","text",draft.memo||"")+'<label class="wide"><input type="checkbox" name="allow_duplicate">同額同日の同じ記録を許可</label>'+primary(editId?"変更を保存":"記録を確定")+'</form>';
  const form=container.querySelector("form");
  function toggle(){const k=form.elements.kind.value;for(const [n,ok] of [["card",["expense","repayment","refund"].includes(k)],["to_account",k==="transfer"],["direction",k==="adjustment"],["linked_transaction",k==="refund"]])form.elements[n].closest("label").classList.toggle("hidden",!ok)}
  form.elements.kind.onchange=toggle;toggle();
  bind(form,async(p,id)=>{if(!["expense","repayment","refund"].includes(p.kind))p.card="";p.amount=Number(p.amount);p.source=draft.source||"web";p.allow_duplicate=p.allow_duplicate==="on";if(editId)p.id=editId;await act(editId?"edit_transaction":"transaction",p,id);if(dialog.open)dialog.close();toView("ledger")});
}
function modal(title,fields,action,convert=p=>p){$("#dialog-content").innerHTML='<h2>'+esc(title)+'</h2><form class="formgrid">'+fields+primary("保存")+'</form>';const form=$("#dialog-content form");bind(form,async(p,id)=>{await act(action,convert(p),id);dialog.close()});dialog.showModal()}
function planForm(p){
 const fields=field("title","名称","text",p.title||"","required")+field("due_on","予定日","date",p.due_on||localDay(),"required")+field("amount","金額","number",p.amount??"","required min=1")+select("category","カテゴリ",opts(cats.map(x=>[x,x]),p.category||"その他"))+select("account","支払口座",acctOpts(p.account))+select("card","またはカード",cardOpts(p.card))+field("memo","メモ","text",p.memo||"");
 modal(p.id?"予定編集":"予定追加",fields,p.id?"edit_plan":"add_plan",q=>({...q,amount:Number(q.amount),...(p.id?{id:p.id}:{})}));
}
document.addEventListener("click",async e=>{
 const b=e.target.closest("button");if(!b)return;
 const ds=b.dataset;
 if(ds.view){toView(ds.view);return}
 try{
 if(ds.setup){modal(acct(ds.setup)+" 初期設定",field("amount","基準残高","number","","required")+field("date","基準日","date",localDay(),"required"),"setup_account",p=>({...p,id:ds.setup,amount:Number(p.amount)}))}
 if(ds.adjust){$("#dialog-content").innerHTML="<h2>残高調整</h2><div id='adjustform'></div>";txForm($("#adjustform"),{kind:"adjustment",account:ds.adjust,date:localDay(),description:"残高調整"});dialog.showModal()}
 if(ds.carddate){modal("次回引落日",field("next_payment_on","引落日","date",data.cards.find(x=>x.id===ds.carddate)?.next_payment_on||""),"card_payment_date",p=>({...p,id:ds.carddate}))}
 if(ds.endsub){modal("サブスク終了予定",field("end_on","終了日（以降の予定を取消）","date",localDay(),"required"),"end_subscription",p=>({...p,id:ds.endsub}))}
 if(ds.edit){let t=data.transactions.find(x=>x.id===ds.edit);$("#dialog-content").innerHTML="<h2>実績編集</h2><div id='editform'></div>";txForm($("#editform"),t,t.id);dialog.showModal()}
 if(ds.void){modal("取引取消（履歴を残します）",field("reason","取消理由","text","","required"),"void_transaction",p=>({...p,id:ds.void}))}
 if(ds.editplan){planForm(data.plans.find(x=>x.id===ds.editplan))}
 if(ds.cancelplan&&confirm("この予定を取り消しますか？"))await act("cancel_plan",{id:ds.cancelplan});
 if(ds.plan){const p=data.plans.find(x=>x.id===ds.plan);modal("支払済みを確定",field("date","実支払日","date",localDay(),"required")+field("amount","実支払額","number",p.amount,"min=1 required")+select("existing_transaction","または既存の出費と紐付け",opts([["","新しい出費を登録"],...data.transactions.filter(t=>t.kind==="expense"&&!t.void&&!data.plans.some(q=>q.linked_transaction===t.id)).map(t=>[t.id,t.date+" "+t.description+" "+yen(t.amount)])])),"settle_plan",q=>({...q,id:p.id,amount:Number(q.amount)}))}
 }catch(err){toast(err.message)}
});
$("#month").value=localDay().slice(0,7);$("#month").onchange=()=>load().catch(e=>toast(e.message));load().catch(e=>{content.textContent="読み込み失敗: "+e.message});
