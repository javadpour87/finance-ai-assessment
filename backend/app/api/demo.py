from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.get("/demo", response_class=HTMLResponse, include_in_schema=False)
async def assessment_demo() -> str:
    """Dependency-free smoke UI for reviewers.

    It deliberately calls the public API surface instead of internal Python
    functions, so success demonstrates auth, ownership, portfolio retrieval,
    and the exact assessment endpoint end-to-end.
    """
    return r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>FinPilot Assessment Smoke Test</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,-apple-system,sans-serif;color:#111827;background:#f8fafc}
body{margin:0;padding:32px}.wrap{max-width:920px;margin:auto}.card{background:white;border:1px solid #e5e7eb;border-radius:16px;padding:24px;box-shadow:0 8px 30px rgba(15,23,42,.06)}
h1{margin-top:0}.muted{color:#64748b}.row{display:grid;grid-template-columns:1fr 1fr;gap:16px}label{display:block;font-size:13px;font-weight:700;margin-bottom:6px}input{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:11px;font:inherit}
button{margin-top:18px;background:#0f172a;color:white;border:0;border-radius:9px;padding:12px 18px;font-weight:700;cursor:pointer}button:disabled{opacity:.5;cursor:wait}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0f172a;color:#e2e8f0;padding:18px;border-radius:12px;min-height:120px}.ok{color:#15803d;font-weight:700}.bad{color:#b91c1c;font-weight:700}
@media(max-width:640px){.row{grid-template-columns:1fr}body{padding:16px}}
</style>
</head>
<body><div class="wrap"><div class="card">
<h1>FinPilot Investment Strategy — Verified Smoke Test</h1>
<p class="muted">This page uses the real backend APIs. It logs in, loads the seeded portfolio, and calls <code>POST /agents/investment-strategy</code>.</p>
<div class="row">
<div><label>Email</label><input id="email" value="demo@finpilot.ai" /></div>
<div><label>Password</label><input id="password" type="password" value="DemoPass123!" /></div>
</div>
<button id="run">Run end-to-end smoke test</button>
<p id="status" class="muted">Ready.</p>
<pre id="out">No test run yet.</pre>
</div></div>
<script>
const $=id=>document.getElementById(id);
async function request(path, options={}){
  const r=await fetch(path, options);
  const text=await r.text();
  let data; try{data=text?JSON.parse(text):null}catch{data=text}
  if(!r.ok) throw new Error(`${r.status} ${r.statusText}: ${typeof data==='string'?data:JSON.stringify(data)}`);
  return data;
}
$('run').onclick=async()=>{
  $('run').disabled=true; $('status').className='muted'; $('status').textContent='Running…'; $('out').textContent='';
  try{
    const auth=await request('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:$('email').value,password:$('password').value})});
    const headers={'Content-Type':'application/json','Authorization':`Bearer ${auth.access_token}`};
    const portfolios=await request('/api/v1/portfolios/',{headers});
    const items=Array.isArray(portfolios)?portfolios:(portfolios.items||portfolios.portfolios||[]);
    const p=items.find(x=>x.name==='Assessment Demo Portfolio') || items[0];
    if(!p) throw new Error('No demo portfolio found. Re-run ./start-demo.sh to seed it.');
    const result=await request('/agents/investment-strategy',{method:'POST',headers,body:JSON.stringify({portfolio_id:p.id,profile:{risk_tolerance:'moderate',time_horizon_years:15,primary_goal:'retirement',liquidity_needs:'low',constraints:[]},question:'How should I think about diversification for the next 15 years?',max_research_holdings:3})});
    $('status').className='ok'; $('status').textContent=`PASS — authenticated, portfolio ${p.id} loaded, strategy returned (${result.grounding_status}).`;
    $('out').textContent=JSON.stringify(result,null,2);
  }catch(e){$('status').className='bad'; $('status').textContent='FAIL'; $('out').textContent=String(e)}
  finally{$('run').disabled=false}
};
</script>
</body></html>'''
