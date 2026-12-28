"""Chromium smoke test, invoked separately from stdlib unittest suite."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tempfile
import threading
from decimal import Decimal as D
from playwright.sync_api import sync_playwright, expect
from bobby.core import Config, replay
from bobby.__main__ import make_server

def main():
    with tempfile.TemporaryDirectory() as root:
        e=replay(Config(D("10000"),D("200"),D("500")))
        password="fixture-browser-password-123456"
        with make_server(e,0,Path(root)/"browser.sqlite",password=password) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch()
                    context=browser.new_context(http_credentials={"username":"bobby","password":password})
                    page=context.new_page()
                    page.goto(f"http://127.0.0.1:{server.server_port}/")
                    expect(page.get_by_role("heading",name="Session administration")).to_be_visible()
                    expect(page.get_by_text("Cash GBP",exact=True)).to_be_visible()
                    page.get_by_role("button",name="Start automatic replay").click()
                    expect(page.get_by_text("Running",exact=True)).to_be_visible()
                    page.get_by_role("button",name="Emergency stop").click()
                    expect(page.get_by_text("Latched",exact=True)).to_be_visible()
                    expect(page.get_by_role("button",name="Start automatic replay")).to_be_disabled()
                    page.get_by_role("link",name="Risk & Journal").click()
                    expect(page.get_by_role("heading",name="Order lifecycle")).to_be_visible()
                    browser.close()
                print("Chromium authenticated dashboard, scheduler and emergency stop PASS")
            finally:server.shutdown();t.join()

if __name__=="__main__":main()
