CREATE TABLE reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT NOT NULL,
  due_at TEXT NOT NULL,
  account TEXT, -- the Google account that holds the event
  calendar_id TEXT,
  event_id TEXT,
  created_at TEXT NOT NULL,
  told_at TEXT
);
CREATE INDEX reminders_due ON reminders (due_at);
