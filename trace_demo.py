"""Generate two real LangSmith runs in a disposable database, never the live schedule."""
import os
import tempfile
import time
from pathlib import Path
from repairconnect.settings import load_env
load_env()
if os.environ.get("LANGSMITH_TRACING","").lower()!="true" or not os.environ.get("LANGSMITH_API_KEY"):
    raise SystemExit("Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env first. No trace was uploaded.")
from langsmith import Client, traceable, get_current_run_tree
from repairconnect.storage import Store, DocumentStore
from repairconnect.workflow import RepairWorkflow
from unittest.mock import patch

import requests
session=requests.Session()
session.trust_env=False
client=Client(session=session)
run_ids=[]

@traceable(name="Assignment evidence: successful confirmation",client=client)
def successful(wf):
    run_ids.append(get_current_run_tree().id)
    return wf.run(1,"1")

@traceable(name="Assignment evidence: injected decision-write failure",client=client)
def failed(wf):
    run_ids.append(get_current_run_tree().id)
    # Trigger a real graph-node error in a deliberately injected test environment.
    with patch.object(wf.store,"apply",side_effect=RuntimeError("Injected database write failure for trace demonstration")):
        return wf.run(2,"1")

with tempfile.TemporaryDirectory() as t:
    store=Store(Path(t)/"trace.sqlite",dsn="")
    store.initialize()
    wf=RepairWorkflow(store,DocumentStore(Path(t)/"trace.jsonl",uri=""))
    print("Success:",successful(wf)["action"])
    try: failed(wf)
    except RuntimeError as exc: print("Expected failure:",exc)
client.flush()
# Read back before writing links: do not label a local ID as a visible cloud trace.
result=[]
for run_id in run_ids:
    for attempt in range(5):
        try:
            run=client.read_run(run_id)
            break
        except Exception:
            if attempt==4: raise
            time.sleep(2)
    if len(result)==0 and run.error:
        raise RuntimeError("Successful trace unexpectedly recorded an error.")
    if len(result)==1 and not run.error:
        raise RuntimeError("Failed trace did not record the expected error.")
    url=client.get_run_url(run=run)
    result.append(url)
    print(url)
out=Path(__file__).resolve().parent/"evidence"/"langsmith-trace-links.txt"
out.write_text("Successful trace: "+result[0]+"\nFailed trace (injected): "+result[1]+"\n",encoding="utf-8")
print("Saved verified URLs in",out)
