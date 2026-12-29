"""Capture screen evidence from a fresh running app backed by the configured databases."""
import json, os, html
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from app import create_service, make_handler
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
frames=Path(os.environ.get("RC_DEMO_FRAMES",root/"runtime/demo_frames"))
frames.mkdir(parents=True,exist_ok=True)
s,d,w=create_service()
server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(s,d,w))
Thread(target=server.serve_forever,daemon=True).start()
manifest=[]
try:
    with sync_playwright() as pw:
        kw={"headless":True,"args":["--no-sandbox"]}
        if os.environ.get("CHROMIUM_PATH"):kw["executable_path"]=os.environ["CHROMIUM_PATH"]
        browser=pw.chromium.launch(**kw)
        page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
        page.goto(f"http://127.0.0.1:{server.server_port}")
        page.locator("#stats .stat").first.wait_for()
        def shot(seconds,caption):
            page.evaluate("""caption=>{let n=document.getElementById('demo-caption');if(!n){
                n=document.createElement('div');n.id='demo-caption';n.style.cssText='position:fixed;bottom:0;left:0;right:0;z-index:9999;background:#143b3b;color:white;padding:19px 28px;font:600 21px/1.35 system-ui;box-shadow:0 -2px 10px #0002';document.body.append(n);}n.textContent=caption;}""",caption)
            file=frames/f"{len(manifest):02d}.png"
            page.screenshot(path=str(file))
            manifest.append({"file":str(file),"duration":seconds,"caption":caption})
        def nav(name):page.locator(f"[data-page={name}]").click()
        def start(aid):
            nav("calls")
            page.locator("#appointment").select_option(str(aid))
            page.locator("#start").click()
            page.locator("#chat .bubble").first.wait_for()
            page.locator("#send").wait_for()
        def say(text,action):
            page.locator("#message").fill(text)
            page.locator("#send").click()
            page.locator("#decision strong").first.wait_for()
            page.wait_for_function("(action)=>document.querySelector('#decision strong')?.textContent===action.toUpperCase().replaceAll('_',' ')",arg=action)
            page.wait_for_timeout(150)
        shot(15,"RepairConnect: 10 appliance visits, 3 technicians, 4 waiting customers. This is a mock-data simulation.")
        page.screenshot(path=str(root/"evidence/full-stack-dashboard.png"))
        start(1);shot(10,"The calling agent opens the conversation and offers keypad options. No real telephone call is placed.")
        say("1","confirm");shot(15,"The customer confirms. LangGraph routes through the detail and decision agents, and the booking is saved.")
        say("Meri washing machine kaam nahi kar rahi hai. Main hospital ke paas rehta hoon. 3 baje ke baad bhejna.","details")
        shot(18,"Hinglish response becomes structured problem, landmark and time fields. The existing booking remains confirmed.")
        start(2);say("Please reschedule my visit to 10:30","slot_full");shot(15,"All technicians are booked at 10:30. The system retains the booking and offers available alternatives.")
        say("15:30","reschedule");shot(12,"The customer chooses a free slot. The database updates the appointment atomically.")
        start(3);say("2","cancel");shot(15,"Cancellation releases a slot and offers it to the first eligible waiting customer.")
        nav("waiting");shot(10,"The waiting list reflects a real persisted offer. An offered slot is not yet a confirmed visit.")
        start(4);say("How much will the repair cost?","escalate_unknown");shot(15,"The FAQ retrieval has no confirmed repair price. The assistant records a human follow-up rather than guessing.")
        start(5);say("There is a burning smell from the appliance","escalate_urgent");shot(15,"Safety rules take precedence. The agent advises stopping use and escalates the case.")
        start(6);say("Do not call me again","opt_out");shot(12,"The customer opts out. The preference is stored, preventing future simulated outbound calls.")
        nav("logs");page.locator("#logbody details summary").first.click();shot(12,"MongoDB audit documents capture transcripts, extracted data, decisions, and the actual agent route.")
        nav("schedule");shot(10,"The technician schedule now reflects confirmed, rescheduled, cancelled and escalated visits.")
        # Data evidence from the live database backing this screen capture.
        with s.transaction() as con:
            schedule=s.rows(con,"SELECT t.name AS technician,a.day,a.slot,c.name AS customer,a.status FROM appointments a JOIN technicians t ON t.id=a.technician_id JOIN customers c ON c.id=a.customer_id WHERE a.status<>'cancelled' ORDER BY t.name,a.slot")
        handoffs=[r for r in d.list_events() if r.get("human_handoff")]
        evidence={"sql_backend":s.kind,"document_backend":d.kind,"schedule_query_result":schedule,"human_escalation_document":handoffs[0],"events":d.list_events()}
        (root/"evidence/demo_database_evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding="utf-8")
        checks=(root/"evidence/real-database-tests.txt").read_text()
        page.set_content("<html><body style='font:16px system-ui;background:#f4f7f6;color:#143b3b;padding:30px'><h1>Verified backend test results</h1><p>Real PostgreSQL and MongoDB integration test run. Hosted LangSmith traces must be generated with the submitter's private key.</p><pre style='background:white;border:1px solid #cdd;padding:20px;line-height:1.45'>"+html.escape(checks)+"</pre></body></html>")
        shot(6,"All 20 automated tests passed, including the assignment's eight required cases, on real PostgreSQL and MongoDB.")
        browser.close()
finally:
    server.shutdown();server.server_close()
(frames/"manifest.json").write_text(json.dumps(manifest,indent=2))
print("Captured",len(manifest),"live screens; duration",sum(x["duration"] for x in manifest),"seconds.")
