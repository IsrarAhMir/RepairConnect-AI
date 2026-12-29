"""Run with python -m unittest discover -s tests -v.
Set REPAIR_TEST_POSTGRES and REPAIR_TEST_MONGO to use fresh, isolated real databases.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from repairconnect.storage import Store, DocumentStore
from repairconnect.workflow import RepairWorkflow
from repairconnect.language import Parsed, extract
from repairconnect.settings import ROOT

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        t=Path(self.temp.name)
        pg=os.environ.get("REPAIR_TEST_POSTGRES")
        mongo=os.environ.get("REPAIR_TEST_MONGO")
        suffix="rc_test_"+uuid4().hex[:12]
        if pg:
            import psycopg
            from psycopg import sql
            from psycopg.conninfo import make_conninfo
            admin=psycopg.connect(pg,autocommit=True)
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(suffix)))
            self.addCleanup(admin.close)
            self.addCleanup(lambda: admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(suffix))))
            self.s=Store(dsn=make_conninfo(pg,dbname=suffix))
        else: self.s=Store(t/"db.sqlite",dsn="")
        self.s.initialize()
        if mongo:
            from pymongo import MongoClient
            client=MongoClient(mongo,serverSelectionTimeoutMS=4000)
            client.admin.command("ping")
            self.d=DocumentStore(collection=client[suffix]["call_events"],uri="")
            self.addCleanup(client.close)
            self.addCleanup(lambda: client.drop_database(suffix))
        else: self.d=DocumentStore(t/"events.jsonl",uri="")
        self.w=RepairWorkflow(self.s,self.d)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ,{"OLLAMA_MODEL":""}).start()
    def run_turn(self,text,id=1,**kwargs):
        result=self.w.run(id,text,**kwargs)
        self.assertEqual(result["log_delivery"],"saved")
        return result
    def test_01_confirm(self):
        r=self.run_turn("1")
        self.assertEqual((r["action"],r["status"]),("confirm","confirmed"))
        self.assertEqual(r["flow"],["Calling Agent","Detail Agent","Decision Agent"])
        self.assertIn("problem",r["missing_fields"])
        self.assertEqual(len(self.d.list_events()),1)
    def test_02_no_answer(self):
        r=self.run_turn("[no answer]")
        self.assertEqual((r["action"],r["status"]),("retry","retry"))
        self.assertEqual(self.s.get(1)["slot"],"09:00")
    def test_03_reversed_confirmation(self):
        self.run_turn("1")
        r=self.run_turn("Actually, I will not be home")
        self.assertEqual((r["action"],r["status"]),("clarify","pending"))
        self.assertEqual(self.s.get(1)["slot"],"09:00")
    def test_04_vague_time(self):
        r=self.run_turn("Come sometime after lunch, maybe")
        self.assertEqual(r["action"],"clarify_time")
        self.assertTrue(r["alternatives"])
        self.assertEqual(self.s.get(1)["slot"],"09:00")
    def test_05_full_slot(self):
        r=self.run_turn("Please reschedule my visit to 10:30")
        self.assertEqual(r["action"],"slot_full")
        self.assertNotIn("10:30",r["alternatives"])
        self.assertEqual(self.s.get(1)["slot"],"09:00")
    def test_06_safety_escalation(self):
        r=self.run_turn("There is a burning smell from the appliance")
        self.assertEqual((r["action"],r["status"]),("escalate_urgent","escalated"))
        self.assertTrue(r["human_handoff"])
        self.assertIn("stop using",r["reply"])
    def test_07_unknown_price(self):
        r=self.run_turn("How much will the repair cost?")
        self.assertEqual(r["action"],"escalate_unknown")
        self.assertTrue(r["human_handoff"])
        self.assertIsNone(r["rag_source"])
        self.assertIn("RAG retrieval",r["flow"])
    def test_08_opt_out(self):
        r=self.run_turn("Do not call me again")
        self.assertEqual(r["action"],"opt_out")
        self.assertEqual(self.s.get(1)["do_not_call"],1)
        self.assertEqual(self.run_turn("1")["action"],"blocked")
    def test_09_cancel_waiting_and_replay(self):
        r=self.run_turn("2",event_id="retry-safe")
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(r["waiting_offer"]["customer"],"Ali Raza")
        self.assertEqual(self.s.get(r["waiting_offer"]["appointment_id"])["status"],"offered")
        replay=self.run_turn("2",event_id="retry-safe")
        self.assertEqual(r,replay)
        self.assertEqual(len(self.s.snapshot()["appointments"]),11)
        self.assertEqual(len(self.d.list_events()),1)
        with self.assertRaises(ValueError): self.w.run(2,"2","retry-safe")
    def test_10_successful_reschedule(self):
        r=self.run_turn("3")
        self.assertEqual(r["action"],"clarify_time")
        r=self.run_turn("15:30")
        self.assertEqual(r["action"],"reschedule")
        self.assertEqual(self.s.get(1)["slot"],"15:30")
    def test_11_hindi_details(self):
        self.run_turn("1")
        r=self.run_turn("Meri washing machine kaam nahi kar rahi hai. Main hospital ke paas rehta hoon. 3 baje ke baad bhejna.")
        self.assertEqual(r["action"],"details")
        self.assertTrue(r["details"]["problem"])
        self.assertTrue(r["details"]["landmark"])
        self.assertEqual(r["details"]["preferred_time"],"after 15:00")
        self.assertEqual(self.s.get(1)["status"],"confirmed")
    def test_12_faq_grounded(self):
        r=self.run_turn("What are your working hours?")
        self.assertEqual(r["action"],"faq")
        self.assertEqual(r["rag_source"],"FAQ-01")
        self.assertIn("9 AM",r["reply"])
    def test_13_invalid_input(self):
        r=self.run_turn("9")
        self.assertEqual(r["action"],"escalate_unclear")
        self.assertTrue(r["human_handoff"])
    def test_14_no_double_booking(self):
        with self.assertRaises(Exception):
            with self.s.transaction(write=True) as con:
                self.s.q(con,"UPDATE appointments SET technician_id=1,slot='09:00' WHERE id=2")
        self.assertEqual(self.s.get(2)["technician_id"],2)
    def test_15_outbox_recovery(self):
        with patch.object(self.d,"save",side_effect=OSError("injected document store outage")):
            r=self.w.run(1,"1","outbox-case")
            self.assertTrue(r["log_delivery"].startswith("pending"))
        self.assertEqual(self.s.get(1)["status"],"confirmed")
        self.assertEqual(self.s.snapshot()["undelivered"],1)
        self.s.flush_logs(self.d)
        self.assertEqual(self.s.snapshot()["undelivered"],0)
        self.assertEqual(len(self.d.list_events()),1)
    def test_16_concurrent_reschedule(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda i:self.w.run(i,"15:30"),[1,2,3]))
        self.assertEqual([r["action"] for r in results],["reschedule"]*3)
        appts=[self.s.get(i) for i in [1,2,3]]
        self.assertEqual(len({(a["technician_id"],a["slot"]) for a in appts}),3)
    def test_17_devanagari(self):
        r=self.run_turn("मेरी वॉशिंग मशीन काम नहीं कर रही है।")
        self.assertEqual(r["language"],"hi")
        self.assertEqual(r["action"],"details")
        self.assertIn("धन्यवाद",r["reply"])
    def test_18_dataset(self):
        rows=[json.loads(l) for l in (ROOT/"data/training_data.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows),12)
        for row in rows: Parsed.model_validate(row["output"])
    def test_19_llm_chain_contract(self):
        from langchain_core.runnables import RunnableLambda
        class TestModel:
            def with_structured_output(self,schema):
                return RunnableLambda(lambda _: schema(intent="details",language="en",problem="Motor stalls"))
        parsed,source=extract("Intermittent behaviour",model=TestModel())
        self.assertEqual(parsed.problem,"Motor stalls",source)
        self.assertIn("LangChain",source)
    def test_20_llm_failure_fallback(self):
        class TestModel:
            def with_structured_output(self,schema): raise RuntimeError("offline")
        parsed,source=extract("Please cancel",model=TestModel())
        self.assertEqual(parsed.intent,"cancel")
        self.assertIn("fallback",source)

    def test_21_live_ollama_client_contract_with_mock_server(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread
        seen=[]
        class MockOllama(BaseHTTPRequestHandler):
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path,body))
                response={"model":"contract-test","created_at":"2026-12-29T00:00:00Z",
                          "message":{"role":"assistant","content":json.dumps({"intent":"details","language":"en","problem":"Motor stalls","landmark":None,"preferred_time":None})},
                          "done":True,"done_reason":"stop","total_duration":1,"prompt_eval_count":15,"eval_count":10}
                raw=(json.dumps(response)+"\n").encode()
                self.send_response(200);self.send_header("Content-Type","application/x-ndjson")
                self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(("127.0.0.1",0),MockOllama)
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,{"OLLAMA_MODEL":"contract-test","OLLAMA_BASE_URL":f"http://127.0.0.1:{server.server_port}"}):
                parsed,source=extract("Intermittent behaviour")
            self.assertEqual(parsed.problem,"Motor stalls",source)
            self.assertEqual(source,"LangChain / local Ollama")
            self.assertEqual(seen[0][0],"/api/chat")
            self.assertIn("format",seen[0][1])
        finally:
            server.shutdown();server.server_close()
    def test_22_mock_inspection_price_grounded(self):
        r=self.run_turn("What is the inspection fee?")
        self.assertEqual(r["action"],"faq")
        self.assertEqual(r["rag_source"],"PRICE-01")
        self.assertIn("₹299",r["reply"])

if __name__=="__main__": unittest.main()
