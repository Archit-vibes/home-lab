-- Names only. Client secrets and tokens are private files in the data folder, never here (D-079).
CREATE TABLE google_accounts (
    slot TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    also TEXT NOT NULL DEFAULT '[]',
    is_default INTEGER NOT NULL DEFAULT 0
);
