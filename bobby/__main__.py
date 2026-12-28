"""Local read-only dashboard and JSON snapshot; no live orders."""
import argparse
from decimal import Decimal as D
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from .core import Config, replay

PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bobby V0.1 Alpha</title><style>body{font:16px system-ui;background:#0b1320;color:#e7eef8;margin:2rem;max-width:1100px}h1{color:#7dd3fc}section{background:#172335;padding:1rem;border-radius:8px;margin:1rem 0}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:.5rem;border-bottom:1px solid #344155}small{color:#b8c8dd}#trades{overflow:auto}</style><h1>Bobby AI MicroTrader</h1><p>V0.1 Alpha • SYNTHETIC PAPER REPLAY • No live orders</p><section id="summary">Loading replay state...</section><section><h2>Completed trades</h2><div id="trades"></div></section><small>Fixed synthetic FX, fees and margin. Immediate marketable fills with configured slippage. Not a profitability test. Read-only local snapshot.</small><script>fetch('/api/state').then(r=>{if(!r.ok)throw Error(r.status);return r.json()}).then(s=>{const summary=document.getElementById('summary');for(const [k,v] of Object.entries({'Mode':s.mode,'GBP balance':s.balance_gbp,'GBP equity':s.equity_gbp,'Round trips':s.trades.length,'Halted':s.halted,'Reason':s.halt_reason??'None'})){const p=document.createElement('p');p.textContent=k+': '+v;summary.append(p)}summary.firstChild.remove();const table=document.createElement('table');const keys=['symbol','side','entry_t','exit_t','gross_fill_gbp','fees_gbp','net_gbp','reason'];const head=table.insertRow();for(const k of keys){const th=document.createElement('th');th.textContent=k;head.append(th)}for(const t of s.trades){const row=table.insertRow();for(const k of keys)row.insertCell().textContent=t[k]}document.getElementById('trades').append(table)}).catch(e=>document.getElementById('summary').textContent='Error loading state: '+e.message)</script></html>'''


def make_server(engine, port=8000):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/state":
                body = json.dumps(engine.snapshot(), default=str).encode()
                kind = "application/json"
            elif self.path == "/":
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
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capital", type=D, required=True)
    p.add_argument("--daily-loss", type=D, required=True)
    p.add_argument("--drawdown", type=D, required=True)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--serve", action="store_true")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    e = replay(Config(args.capital, args.daily_loss, args.drawdown), args.seed, args.seconds)
    if args.serve:
        with make_server(e, args.port) as server:
            print(f"Synthetic dashboard: http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    else:
        print(json.dumps(e.snapshot(), default=str, indent=2))


if __name__ == "__main__":
    main()
