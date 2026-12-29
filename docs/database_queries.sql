-- Tomorrow's schedule by technician (PostgreSQL, adjust if using a different locale).
SELECT t.name AS technician, a.day, a.slot, c.name AS customer, a.status
FROM appointments a
JOIN technicians t ON t.id = a.technician_id
JOIN customers c ON c.id = a.customer_id
WHERE a.day = ((CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Kolkata')::date + 1)::text
  AND a.status <> 'cancelled'
ORDER BY t.name, a.slot;

-- Audit a call turn.
SELECT customer_text, intent, action, reason, created_at
FROM call_responses ORDER BY created_at DESC LIMIT 10;

-- MongoDB shell equivalent for inspectable handoff documents:
-- db.call_events.find({human_handoff: true}).sort({created_at: -1}).limit(1)
