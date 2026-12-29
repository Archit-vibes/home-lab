CREATE TABLE reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT NOT NULL,
  due_at TEXT NOT NULL,
  calendar_id TEXT,
  event_id TEXT,
  created_at TEXT NOT NULL,
  told_at TEXT
);
CREATE INDEX reminders_due ON reminders (due_at);
