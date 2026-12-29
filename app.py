"""Local dashboard and JSON API. Run with python app.py."""
import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import os
from repairconnect.settings import ROOT, load_env
load_env()
from repairconnect.storage import Store, DocumentStore
from repairconnect.workflow import RepairWorkflow

def create_service():
    store=Store()
    store.initialize()
    documents=DocumentStore()
    workflow=RepairWorkflow(store,documents)
    try: store.flush_logs(documents)
    except Exception: pass
    return store,documents,workflow

def make_handler(store, documents, workflow):
    class Handler(BaseHTTPRequestHandler):
        def send_json(self, payload, status=200):
            self._send(json.dumps(payload,ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8",status)
        def _send(self, data, kind, status=200):
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            path=urlparse(self.path).path
            try:
                if path=="/api/state":
                    snapshot=store.snapshot()
                    try: logs=documents.list_events()
                    except Exception: logs=[]
                    self.send_json(dict(snapshot,logs=logs,documents=documents.kind,
                        llm=os.environ.get("OLLAMA_MODEL") or "Rules-only (configure Ollama)",
                        trace_configured=os.environ.get("LANGSMITH_TRACING","").lower()=="true" and bool(os.environ.get("LANGSMITH_API_KEY"))))
                elif path=="/api/health":
                    self.send_json({"status":"ok","sql":store.kind,"documents":documents.kind,"orchestration":"LangGraph"})
                elif path in ("/","/style.css","/app.js"):
                    file=ROOT/"static"/("index.html" if path=="/" else path[1:])
                    self._send(file.read_bytes(),(mimetypes.guess_type(file)[0] or "text/plain")+"; charset=utf-8")
                else: self.send_json({"error":"Not found"},404)
            except Exception as exc:
                self.send_json({"error":str(exc)},500)
        def do_POST(self):
            path=urlparse(self.path).path
            if path not in ("/api/turn","/api/start"): return self.send_json({"error":"Not found"},404)
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=12000: raise ValueError("Invalid request size.")
                data=json.loads(self.rfile.read(n))
                if not isinstance(data,dict): raise ValueError("Expected a JSON object.")
                aid=int(data["appointment_id"])
                if path=="/api/start":
                    appt=store.get(aid)
                    if appt["do_not_call"] or appt["status"]=="cancelled":
                        return self.send_json({"error":"This appointment is cancelled or the customer has opted out."},409)
                    reply=f"Hello {appt['name'].split()[0]}, this is RepairConnect. Your {appt['appliance'].lower()} repair visit is booked for {appt['day']} at {appt['slot']}. Press 1 to confirm, 2 to cancel, or 3 to reschedule."
                    return self.send_json({"reply":reply})
                event_id=data.get("event_id")
                if event_id is not None and (not isinstance(event_id,str) or not 1<=len(event_id)<=100):
                    raise ValueError("Invalid event ID.")
                result=workflow.run(aid,data["text"],event_id)
                self.send_json(result)
            except (ValueError,KeyError,TypeError) as exc:
                self.send_json({"error":str(exc)},400)
            except Exception as exc:
                self.send_json({"error":f"Unable to process the turn: {type(exc).__name__}. Check the terminal."},500)
                raise
    return Handler

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    st,ds,wf=create_service()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),make_handler(st,ds,wf))
    print(f"RepairConnect is running at http://127.0.0.1:{args.port}")
    print(f"Data: {st.kind} / {ds.kind}. Press Ctrl+C to stop.",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
