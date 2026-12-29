"""Optional manual browser smoke test; requires Playwright and Chromium."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import ThreadingHTTPServer
import os
from app import make_handler
from repairconnect.storage import Store, DocumentStore
from repairconnect.workflow import RepairWorkflow
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
with TemporaryDirectory() as tmp:
    s=Store(Path(tmp)/"test.db",dsn="");s.initialize()
    d=DocumentStore(Path(tmp)/"events.jsonl",uri="")
    w=RepairWorkflow(s,d)
    server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s,d,w))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            kwargs={"headless":True,"args":["--no-sandbox"]}
            if os.environ.get("CHROMIUM_PATH"): kwargs["executable_path"]=os.environ["CHROMIUM_PATH"]
            browser=pw.chromium.launch(**kwargs)
            page=browser.new_page(viewport={"width":1440,"height":960},device_scale_factor=1)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.locator("#stats .stat").first.wait_for()
            assert page.locator("#queue tr").count()==7
            page.screenshot(path=str(root/"evidence/dashboard.png"),full_page=True)
            page.locator("[data-page=calls]").click()
            page.locator("#appointment").select_option("1")
            page.locator("#start").click()
            page.locator("#chat .bubble").first.wait_for()
            page.locator('[data-say="1"]').click()
            page.get_by_text("CONFIRM",exact=True).wait_for()
            assert s.get(1)["status"]=="confirmed"
            page.locator("#message").fill("Meri washing machine kaam nahi kar rahi hai. Main hospital ke paas rehta hoon. 3 baje ke baad bhejna.")
            page.locator("#send").click()
            page.get_by_text("DETAILS",exact=True).wait_for()
            assert "after 15:00" in page.locator("#json").inner_text()
            page.screenshot(path=str(root/"evidence/call-simulator.png"),full_page=True)
            page.locator("[data-page=logs]").click()
            assert page.locator("#logbody details").count()==2
            page.locator("#logbody details summary").first.click()
            assert "customer_text" in page.locator("#logbody details pre").first.inner_text()
            page.locator("[data-page=schedule]").click()
            page.locator("#techfilter").select_option("1")
            assert page.locator("#schedulebody tr").count()==4
            page.locator("[data-page=waiting]").click()
            assert page.locator("#waitbody tr").count()==4
            page.set_viewport_size({"width":390,"height":844})
            page.locator("[data-page=overview]").click()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),"Mobile horizontal overflow"
            assert not errors,errors
            browser.close()
            print("PASS: desktop and mobile dashboard, call confirmation, Hindi details, log inspection, technician filter and waiting list; no browser JS errors.")
    finally:
        server.shutdown()
        server.server_close()
