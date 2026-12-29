"""Relational source of truth, transactional scheduler and document outbox."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
from .settings import ROOT, tomorrow

SLOTS = ["09:00", "10:30", "12:00", "14:00", "15:30", "17:00"]
CUSTOMERS = [
    ("Aamir Shah", "Washing machine", "Near City Hospital"),
    ("Neha Sharma", "Refrigerator", "Opposite Central Park"),
    ("Ravi Kumar", "Air conditioner", "Behind Green Pharmacy"),
    ("Sana Malik", "Microwave", "Near Water Tank"),
    ("Arjun Das", "Washing machine", "Sunrise Apartments"),
    ("Meera Verma", "Refrigerator", "Near Post Office"),
    ("Farhan Khan", "Air conditioner", "Next to Market Gate"),
    ("Priya Joshi", "Dishwasher", "Opposite Library"),
    ("Ishaan Gupta", "Geyser", "Lake View Colony"),
    ("Kavya Singh", "Microwave", "Near Bus Stand"),
    ("Ali Raza", "Refrigerator", "Rose Enclave"),
    ("Pooja Patel", "Washing machine", "Near Clock Tower"),
    ("Dev Mishra", "Geyser", "Maple Road"),
    ("Zoya Khan", "Air conditioner", "Hill Street"),
]


class Store:
    def __init__(self, path=None, dsn=None):
        self.dsn = os.environ.get("POSTGRES_DSN", "") if dsn is None else dsn
        self.path = Path(path or ROOT / "runtime" / "repair.db")
        self.kind = "PostgreSQL" if self.dsn else "SQLite demo"
        if not self.dsn:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def transaction(self, write=False):
        if self.dsn:
            import psycopg
            from psycopg.rows import dict_row
            con = psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=5)
        else:
            con = sqlite3.connect(self.path, timeout=10)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            if write:
                con.execute("BEGIN IMMEDIATE")
        try:
            # Serialize the single scheduler's writes, including multi-process webhooks.
            if write and self.dsn:
                con.execute("SELECT pg_advisory_xact_lock(927661)")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def q(self, con, sql, params=()):
        return con.execute(sql.replace("?", "%s") if self.dsn else sql, params)

    def rows(self, con, sql, params=()):
        return [dict(r) for r in self.q(con, sql, params).fetchall()]

    def initialize(self):
        with self.transaction(write=True) as con:
            for sql in (ROOT / "repairconnect/schema.sql").read_text().split(";"):
                if sql.strip():
                    self.q(con, sql)
            if not self.rows(con, "SELECT id FROM customers LIMIT 1"):
                self.seed(con)

    def seed(self, con):
        for i, (name, appliance, landmark) in enumerate(CUSTOMERS, 1):
            self.q(con, "INSERT INTO customers(id,name,appliance,landmark) VALUES(?,?,?,?)",
                   (i, name, appliance, landmark))
        for i, name in enumerate(["Sameer", "Anita", "Vikram"], 1):
            self.q(con, "INSERT INTO technicians VALUES(?,?)", (i, name))
        for i in range(1, 11):
            self.q(con, "INSERT INTO appointments(id,customer_id,technician_id,day,slot,status) VALUES(?,?,?,?,?,?)",
                   (i, i, (i-1)%3+1, tomorrow(), SLOTS[(i-1)//3], "pending"))
        for i in range(11, 15):
            self.q(con, "INSERT INTO waiting_list(customer_id,priority) VALUES(?,?)", (i, i-10))

    def get(self, appointment_id, con=None):
        if con is None:
            with self.transaction() as c:
                return self.get(appointment_id, c)
        rows = self.rows(con, """SELECT a.*, c.name, c.appliance, c.landmark AS customer_landmark,
            c.do_not_call, t.name AS technician FROM appointments a
            JOIN customers c ON c.id=a.customer_id
            LEFT JOIN technicians t ON t.id=a.technician_id WHERE a.id=?""", (appointment_id,))
        if not rows:
            raise ValueError("Appointment not found.")
        return rows[0]

    def snapshot(self):
        with self.transaction() as con:
            ids = self.rows(con, "SELECT id FROM appointments ORDER BY day,slot,technician_id,id")
            appointments = [self.get(i["id"], con) for i in ids]
            waiting = self.rows(con, """SELECT w.*,c.name,c.appliance FROM waiting_list w
                JOIN customers c ON c.id=w.customer_id ORDER BY priority""")
            events = self.rows(con, "SELECT * FROM call_responses ORDER BY created_at DESC LIMIT 50")
            technicians = self.rows(con, "SELECT * FROM technicians ORDER BY id")
            pending = self.rows(con, "SELECT COUNT(*) AS n FROM event_outbox WHERE delivered=0")[0]["n"]
        return dict(appointments=appointments, waiting=waiting, events=events, technicians=technicians,
                    sql=self.kind, undelivered=pending)

    def available(self, con, day, appointment_id):
        occupied = {(r["technician_id"], r["slot"]) for r in self.rows(con,
            "SELECT technician_id,slot FROM appointments WHERE day=? AND status<>'cancelled' AND id<>?",
            (day, appointment_id))}
        technicians = self.rows(con, "SELECT * FROM technicians ORDER BY id")
        return [{"technician_id": t["id"], "technician": t["name"], "slot": slot}
                for slot in SLOTS for t in technicians if (t["id"], slot) not in occupied]

    def _offer_waiting(self, con, appt):
        candidates = self.rows(con, """SELECT w.customer_id,c.name FROM waiting_list w JOIN customers c
            ON c.id=w.customer_id WHERE w.status='waiting' AND c.do_not_call=0 ORDER BY w.priority LIMIT 1""")
        if not candidates:
            return None
        person = candidates[0]
        new_id = self.rows(con, "SELECT COALESCE(MAX(id),0)+1 AS id FROM appointments")[0]["id"]
        self.q(con, "INSERT INTO appointments(id,customer_id,technician_id,day,slot,status) VALUES(?,?,?,?,?,?)",
               (new_id, person["customer_id"], appt["technician_id"], appt["day"], appt["slot"], "offered"))
        self.q(con, "UPDATE waiting_list SET status='offered' WHERE customer_id=?", (person["customer_id"],))
        return {"appointment_id": new_id, "customer": person["name"], "slot": appt["slot"]}

    def apply(self, state, decide):
        """Apply a decision and store its audit event in the same transaction.
        Replayed event IDs return the original response without any duplicate changes.
        """
        with self.transaction(write=True) as con:
            prior = self.rows(con, "SELECT payload FROM event_outbox WHERE event_id=?", (state["event_id"],))
            if prior:
                payload = json.loads(prior[0]["payload"])
                if payload["appointment_id"] != state["appointment_id"] or payload["customer_text"] != state["text"]:
                    raise ValueError("Event ID already used for a different request.")
                return payload
            appt = self.get(state["appointment_id"], con)
            result = decide(con, appt)
            payload = dict(result, event_id=state["event_id"], appointment_id=appt["id"],
                           customer_text=state["text"], intent=state["intent"], details=state.get("details", {}),
                           language=state.get("language", "en"), rag_source=state.get("rag_source"),
                           parser=state.get("parser"), flow=state.get("flow", [])+["Decision Agent"],
                           created_at=datetime.now(timezone.utc).isoformat())
            self.q(con, "INSERT INTO call_responses VALUES(?,?,?,?,?,?,?)", (payload["event_id"], appt["id"],
                   state["text"], state["intent"], result["action"], result["reason"], payload["created_at"]))
            self.q(con, "INSERT INTO event_outbox(event_id,payload) VALUES(?,?)",
                   (state["event_id"], json.dumps(payload, ensure_ascii=False)))
            return payload

    def flush_logs(self, documents):
        with self.transaction(write=True) as con:
            for row in self.rows(con, "SELECT event_id,payload FROM event_outbox WHERE delivered=0"):
                documents.save(json.loads(row["payload"]))
                self.q(con, "UPDATE event_outbox SET delivered=1 WHERE event_id=?", (row["event_id"],))


class DocumentStore:
    def __init__(self, path=None, uri=None, collection=None):
        self.path = Path(path or ROOT / "runtime" / "events.jsonl")
        uri = os.environ.get("MONGODB_URI", "") if uri is None else uri
        self.collection = collection
        self.kind = "MongoDB" if uri or collection is not None else "JSONL demo"
        if uri:
            from pymongo import MongoClient
            self.client = MongoClient(uri, serverSelectionTimeoutMS=4000)
            self.client.admin.command("ping")
            self.collection = self.client[os.environ.get("MONGODB_DATABASE", "repairconnect")]["call_events"]
        if self.collection is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def save(self, event):
        if self.collection is not None:
            self.collection.replace_one({"_id": event["event_id"]}, dict(event, _id=event["event_id"]), upsert=True)
        else:
            events = self.list_events()
            if not any(e["event_id"] == event["event_id"] for e in events):
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(event, ensure_ascii=False)+"\n")

    def list_events(self):
        if self.collection is not None:
            return [{k: v for k,v in r.items() if k != "_id"} for r in
                    self.collection.find().sort("created_at", -1).limit(100)]
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()][::-1]
