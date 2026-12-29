CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, appliance TEXT NOT NULL,
    landmark TEXT NOT NULL, do_not_call INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    technician_id INTEGER REFERENCES technicians(id), day TEXT NOT NULL,
    slot TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','confirmed','cancelled','retry','offered','escalated')),
    problem TEXT, landmark TEXT, preferred_time TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS unique_live_slot
ON appointments(technician_id, day, slot)
WHERE status <> 'cancelled';
CREATE TABLE IF NOT EXISTS waiting_list (
    customer_id INTEGER PRIMARY KEY REFERENCES customers(id), priority INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting' CHECK(status IN ('waiting','offered'))
);
CREATE TABLE IF NOT EXISTS call_responses (
    event_id TEXT PRIMARY KEY, appointment_id INTEGER NOT NULL REFERENCES appointments(id),
    customer_text TEXT NOT NULL, intent TEXT NOT NULL, action TEXT NOT NULL,
    reason TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_outbox (
    event_id TEXT PRIMARY KEY REFERENCES call_responses(event_id),
    payload TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0
);
