"""Synthetic replay controller and local-only emergency-stop UI."""
from decimal import Decimal as D
from threading import RLock
from .execution import PaperEngine, Limits, opportunity
from .marketdata import QuoteEvent
from .intelligence import FeatureEngine, NS

class Session:
    def __init__(self,capital,loss,drawdown):
        self.lock=RLock()
        self.engine=PaperEngine(Limits(capital,loss,drawdown))
        self.features=FeatureEngine()
        self.step=0
        self.base=1767225600*NS
        self.latest=None

    def advance(self,count=1):
        with self.lock:
            for _ in range(count):
                self.step+=1
                t=self.step
                for i,c in enumerate(("MESH6","MNQH6")):
                    p=(24000 if i==0 else 80000)+(t%31)
                    ns=self.base+t*100_000_000+i
                    q=QuoteEvent(c,ns,ns,t*2+i,p,p+1,1,1,"m4_fixture","synthetic")
                    self.engine.ingest(q)
                    f=self.features.push(q)
                    if f is not None:self.latest=f
                # Explicit mechanical fixture, not an approved predictive model.
                e=self.engine
                if not e.halted and not e.active():
                    if e.position and t%20==10:
                        e.submit(e.contract,-1 if e.position>0 else 1,abs(e.position),True)
                    elif not e.position and t%20==0:
                        # Candidate score uses an explicitly artificial prediction.
                        prediction={"long_ticks":8,"short_ticks":-8,"observations":100}
                        side,scores=opportunity(prediction,"MESH6",e.limits)
                        e.log("fixture_score",scores={str(k):str(v) for k,v in scores.items()},side=side)
                        if side:e.submit("MESH6",side,1)
            return self.snapshot()

    def stop(self):
        with self.lock:
            self.engine.halt()
            return self.snapshot()

    def snapshot(self):
        with self.lock:
            return dict(self.engine.snapshot(),step=self.step,release="0.4.0-alpha",
                        warning="Mechanical synthetic fixture. No validated AI model or genuine market data. Advance replay to process pending flatten orders.")

PAGE='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bobby Risk Centre</title><style>body{font:16px system-ui;background:#0b1320;color:#e7eef8;margin:2rem;max-width:1200px}a,h1{color:#7dd3fc}section{background:#172335;padding:1rem;border-radius:8px;margin:1rem 0}button{padding:.7rem;margin:.3rem;font:inherit;cursor:pointer}#stop{background:#b91c1c;color:white}pre{white-space:pre-wrap;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{padding:.4rem;text-align:left;border-bottom:1px solid #344155}.scroll{overflow:auto}</style><h1>Risk & Execution Centre</h1><p>SYNTHETIC PAPER ONLY — no broker connection</p><nav><a href="/">Command Centre</a> | <a href="/intelligence">AI Intelligence</a></nav><section><button id="step">Advance 100 ms</button><button id="run">Advance 10 seconds</button><button id="stop">Emergency stop</button><p id="warning"></p><pre id="state"></pre></section><section><h2>Order lifecycle</h2><div class="scroll" id="orders"></div></section><section><h2>Transaction & decision journal</h2><div class="scroll" id="journal"></div></section><script>
const el=id=>document.getElementById(id);const token="__TOKEN__";
function table(root,rows,keys){const t=document.createElement('table');const h=t.insertRow();for(const k of keys){const c=document.createElement('th');c.textContent=k;h.append(c)}for(const r of rows){const row=t.insertRow();for(const k of keys)row.insertCell().textContent=typeof r[k]==='object'?JSON.stringify(r[k]):(r[k]??'')}root.replaceChildren(t)}
function render(s){el('warning').textContent=s.warning;el('state').textContent=JSON.stringify({cash_gbp:s.cash_gbp,equity_gbp:s.equity_gbp,position:s.position,halted:s.halted,reason:s.reason,flatten_pending:s.flatten_pending,step:s.step},null,2);table(el('orders'),s.orders,['id','contract','side','qty','remaining','status','reduce_only']);table(el('journal'),s.journal.slice(-200).reverse(),['index','ns','event','order','contract','qty','price_ticks','fee_gbp','realized_gbp','reason']);el('stop').disabled=s.halted}
async function call(path,method='GET'){try{const r=await fetch(path,{method,headers:{'X-Bobby-Token':token}});if(!r.ok)throw Error(r.status);render(await r.json())}catch(e){el('warning').textContent='Request failed: '+e.message}}
el('step').onclick=()=>call('/api/execution/step','POST');el('run').onclick=()=>call('/api/execution/run','POST');el('stop').onclick=()=>call('/api/execution/stop','POST');call('/api/execution');
</script></html>'''
