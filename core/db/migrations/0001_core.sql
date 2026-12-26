CREATE TABLE commands (
  id INTEGER PRIMARY KEY,
  phrase TEXT NOT NULL,
  phrase_key TEXT NOT NULL,
  skill TEXT NOT NULL,
  action TEXT NOT NULL,
  args TEXT NOT NULL DEFAULT '{}',
  enabled INTEGER NOT NULL DEFAULT 1,
  seed_key TEXT UNIQUE,
  deleted INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX commands_live_phrase ON commands (phrase_key) WHERE deleted = 0;
CREATE TABLE profiles (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('face', 'voice')),
  embedding BLOB NOT NULL,
  model TEXT NOT NULL,
  source TEXT CHECK (source IN ('phone', 'laptop')),
  created_at TEXT NOT NULL
);
CREATE TABLE sessions (
  id TEXT PRIMARY KEY,
  device TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE TABLE history (
  id INTEGER PRIMARY KEY,
  heard_text TEXT,
  action TEXT,
  result TEXT NOT NULL,
  status TEXT NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('typed', 'voice', 'event')),
  created_at TEXT NOT NULL
);
CREATE TABLE settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
