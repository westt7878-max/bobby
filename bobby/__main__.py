"""Local read-only dashboard and JSON snapshot; no live orders."""
import argparse
from decimal import Decimal as D
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import os
import base64
from pathlib import Path
from threading import Thread, Event
from .release import Guard
from .execution_ui import PAGE as EXECUTION_PAGE
from .operations import Operations
from .readiness import readiness
from .operations_ui import PAGE as OPERATIONS_PAGE
from .core import Config, replay
from .research_demo import demo
from .backtest import Experiment, experiment
from .research_ui import PAGE as RESEARCH_PAGE
from functools import lru_cache

PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bobby V0.9 RC1 — Legacy replay</title><style>body{font:16px system-ui;background:#0b1320;color:#e7eef8;margin:2rem;max-width:1100px}h1{color:#7dd3fc}section{background:#172335;padding:1rem;border-radius:8px;margin:1rem 0}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:.5rem;border-bottom:1px solid #344155}small{color:#b8c8dd}#trades{overflow:auto}</style><h1>Bobby AI MicroTrader</h1><p>V0.1 Alpha • SYNTHETIC PAPER REPLAY • No live orders</p><nav><a style="color:#7dd3fc" href="/intelligence">AI intelligence and roadmap</a> | <a style="color:#7dd3fc" href="/execution">Risk &amp; Execution Centre</a> | <a style="color:#7dd3fc" href="/research">Research Laboratory</a></nav><section id="summary">Loading replay state...</section><section><h2>Completed trades</h2><div id="trades"></div></section><small>Fixed synthetic FX, fees and margin. Immediate marketable fills with configured slippage. Not a profitability test. Read-only local snapshot.</small><script>fetch('/api/state').then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(s=>{const summary=document.getElementById('summary');for(const [k,v] of Object.entries({'Mode':s.mode,'GBP balance':s.balance_gbp,'GBP equity':s.equity_gbp,'Round trips':s.trades.length,'Halted':s.halted,'Reason':s.halt_reason??'None'})){const p=document.createElement('p');p.textContent=k+': '+v;summary.append(p)}summary.firstChild.remove();const table=document.createElement('table');const keys=['symbol','side','entry_t','exit_t','gross_fill_gbp','fees_gbp','net_gbp','reason'];const head=table.insertRow();for(const k of keys){const th=document.createElement('th');th.textContent=k;head.append(th)}for(const t of s.trades){const row=table.insertRow();for(const k of keys)row.insertCell().textContent=t[k]}document.getElementById('trades').append(table)}).catch(e=>document.getElementById('summary').textContent='Error loading state: '+e.message)</script></html>'''


INTELLIGENCE_PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bobby AI Intelligence</title><style>body{font:16px system-ui;background:#0b1320;color:#e7eef8;margin:2rem;max-width:1100px}h1,a{color:#7dd3fc}section{background:#172335;padding:1rem;border-radius:8px;margin:1rem 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}article{background:#213049;border-radius:8px;padding:12px}small{color:#b8c8dd}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.5rem;border-bottom:1px solid #344155}.scroll{overflow:auto}select{font:inherit;padding:.4rem}</style><h1>Bobby AI Intelligence</h1><p>V0.3 Alpha | SYNTHETIC RESEARCH ONLY | Execution disabled</p><nav><a href="/">Paper replay</a></nav><section id="summary">Loading...</section><section><h2>Agent monitor</h2><label>Prediction horizon <select id="horizon"><option>5</option><option>15</option><option>30</option><option>60</option></select> seconds</label><div class="grid" id="agents"></div></section><section><h2>Model registry and challenger comparison</h2><div class="scroll" id="models"></div><div id="comparisons"></div><small>Lower validation RMSE is not evidence of trading profitability. No promotion is available.</small></section><section><h2>Roadmap and open dependencies</h2><p>M0 approved · M1 approved · M2 conditional: genuine feed blocked · M3 research foundation · M4 event-time paper execution · M5 independent financial validation · M6 dashboard and monitoring · M7 deployment and QA · M8 operational beta.</p><p>Next UI: live data health, feature drift, model calibration, walk-forward results, risk and ledger reconciliation. No real-money execution in beta.</p></section><script>
const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n};const fmt=v=>typeof v==='number'?v.toFixed(3):String(v);let state;
function render(){const h=Number(document.getElementById('horizon').value);const root=document.getElementById('agents');root.replaceChildren();for(const a of state.agents){const card=node('article','');card.append(node('h3',a.agent.replaceAll('_',' ')));for(const [k,v] of Object.entries(a)){if(k==='agent'||k==='predictions')continue;card.append(node('p',k+': '+fmt(v)))}const p=(a.predictions||[]).find(x=>x.horizon===h);if(p)for(const [k,v] of Object.entries(p))if(k!=='horizon')card.append(node('p',k+': '+fmt(v)));root.append(card)}
const table=node('table','');const keys=['index','horizon','training_samples','samples','rmse_ticks','status'];const head=table.insertRow();for(const k of keys)head.append(node('th',k));for(const m of state.models.filter(x=>x.horizon===h)){const row=table.insertRow();for(const k of keys)row.append(node('td',fmt(m[k])))}document.getElementById('models').replaceChildren(table);
const c=document.getElementById('comparisons');c.replaceChildren();const ids=new Set(state.models.filter(x=>x.horizon===h).map(x=>x.id));for(const x of state.comparisons.filter(x=>ids.has(x.champion)))c.append(node('p',x.challenger.slice(0,8)+' vs '+x.champion.slice(0,8)+' | RMSE '+fmt(x.challenger_rmse)+' vs '+fmt(x.champion_rmse)+' | promotion '+x.promotion))}
document.getElementById('horizon').addEventListener('change',()=>{if(state)render()});fetch('/api/intelligence').then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(s=>{state=s;document.getElementById('summary').replaceChildren(node('p',s.mode+' | '+s.feature_count+' feature rows | '+s.models.length+' research candidates'),node('p',s.warning),node('p','Genuine data: '+s.genuine_data));render()}).catch(e=>document.getElementById('summary').textContent='Error: '+e.message);
</script></html>'''

def make_server(engine, port=8000, db_path=":memory:", *, password=None, heartbeat=None):
    if db_path!=":memory:" and (not password or len(password)<24):
        raise ValueError("persistent server requires a password of at least 24 characters")
    guard=Guard(db_path) if db_path!=":memory:" else None
    try:
        research = demo()
        session = Operations(engine.cfg.capital, engine.cfg.daily_loss, engine.cfg.drawdown, db_path)
        if guard and guard.unclean:session.stop()
    except BaseException:
        if guard:guard.close()
        raise
    token = secrets.token_hex(32)
    @lru_cache(maxsize=1)
    def research_report():
        return experiment(Experiment(capital=engine.cfg.capital, loss=engine.cfg.daily_loss, drawdown=engine.cfg.drawdown))
    class Handler(BaseHTTPRequestHandler):
        def authorized(self):
            if password is None:return True
            expected="Basic "+base64.b64encode(("bobby:"+password).encode()).decode()
            if secrets.compare_digest(self.headers.get("Authorization",""),expected):return True
            self.send_response(401)
            self.send_header("WWW-Authenticate",'Basic realm="Bobby local"')
            self.send_header("Cache-Control","no-store")
            self.end_headers();return False
        def end_headers(self):
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            super().end_headers()
        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403);return
            if not self.authorized():return
            if self.path == "/alpha":
                body = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Alpha Research Centre</title><h1>Alpha Research Centre</h1><p>V1.1 research only. No validated edge or model activation.</p><a href="/">Command Centre</a><h2>Research modules</h2><p>Order flow imbalance, microprice, volatility, cross-market lead/lag, purged logistic model competition and calibration.</p><h2>Private research</h2><p>Run python -m bobby.alpha_research --help locally. Reports are not served or uploaded automatically. One historical window is exploratory only.</p></html>').encode()
                kind = "text/html; charset=utf-8"
            elif self.path == "/api/readiness":
                body = json.dumps(readiness()).encode()
                kind = "application/json"
            elif self.path == "/api/operations/report":
                body = json.dumps(session.snapshot()["report"]).encode()
                kind = "application/json"
            elif self.path == "/api/research":
                body = json.dumps(research_report(), allow_nan=False).encode()
                kind = "application/json"
            elif self.path == "/research":
                body = RESEARCH_PAGE.encode()
                kind = "text/html; charset=utf-8"
            elif self.path == "/api/execution":
                body = json.dumps(session.snapshot(), default=str).encode()
                kind = "application/json"
            elif self.path == "/execution":
                body = EXECUTION_PAGE.replace("__TOKEN__", token).encode()
                kind = "text/html; charset=utf-8"
            elif self.path == "/api/state":
                body = json.dumps(engine.snapshot(), default=str).encode()
                kind = "application/json"
            elif self.path == "/api/intelligence":
                body = json.dumps(research, allow_nan=False).encode()
                kind = "application/json"
            elif self.path == "/intelligence":
                body = INTELLIGENCE_PAGE.encode()
                kind = "text/html; charset=utf-8"
            elif self.path == "/":
                body = OPERATIONS_PAGE.replace("__TOKEN__", token).encode()
                kind = "text/html; charset=utf-8"
            elif self.path == "/legacy":
                body = PAGE.encode()
                kind = "text/html; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403);return
            if not self.authorized():return
            if not secrets.compare_digest(self.headers.get("X-Bobby-Token",""),token):
                self.send_error(403); return
            origin=self.headers.get("Origin")
            if origin and origin != f"http://127.0.0.1:{self.server.server_port}":
                self.send_error(403); return
            actions={"/api/execution/step":lambda:session.advance(1),
                     "/api/execution/run":lambda:session.advance(100),
                     "/api/execution/stop":session.stop,
                     "/api/operations/start":session.start,
                     "/api/operations/pause":session.pause}
            if self.path not in actions:
                self.send_error(404);return
            try:
                body=json.dumps(actions[self.path](),default=str).encode()
            except (ValueError, RuntimeError):
                self.send_error(409);return
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers();self.wfile.write(body)
    heartbeat_stop=Event()
    heartbeat_thread=None
    class Server(ThreadingHTTPServer):
        def server_close(self):
            super().server_close()
            heartbeat_stop.set()
            if heartbeat_thread:heartbeat_thread.join()
            clean=not session.fault
            session.close()
            if guard and not getattr(self,"guard_closed",False):
                guard.close(clean=clean);self.guard_closed=True
    try:
        server=Server(("127.0.0.1", port), Handler)
    except Exception:
        session.close()
        if guard:guard.close()
        raise
    session.launch()
    if heartbeat:
        def pulse():
            while not heartbeat_stop.is_set():
                with session.lock:
                    if session.fault:return
                    Path(heartbeat).touch()
                heartbeat_stop.wait(1)
        heartbeat_thread=Thread(target=pulse,daemon=True);heartbeat_thread.start()
    return server


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capital", type=D, required=True)
    p.add_argument("--daily-loss", type=D, required=True)
    p.add_argument("--drawdown", type=D, required=True)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--serve", action="store_true")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default="data/private/operations.sqlite")
    p.add_argument("--heartbeat")
    args = p.parse_args()
    os.umask(0o077)
    e = replay(Config(args.capital, args.daily_loss, args.drawdown), args.seed, args.seconds)
    if args.serve:
        with make_server(e, args.port, args.db,password=os.environ.get("BOBBY_PASSWORD"),heartbeat=args.heartbeat) as server:
            print(f"Synthetic dashboard: http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    else:
        print(json.dumps(e.snapshot(), default=str, indent=2))


if __name__ == "__main__":
    main()
