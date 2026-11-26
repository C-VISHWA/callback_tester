"""SQLite store. All correctness guarantees (dedupe, exactly-once ledger) are
enforced by UNIQUE/PRIMARY KEY constraints, not by application-level checks."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions(
  txn_id TEXT PRIMARY KEY, status TEXT NOT NULL, final_at REAL, first_seen REAL);
CREATE TABLE IF NOT EXISTS callbacks_seen(
  dedupe_key TEXT PRIMARY KEY, txn_id TEXT, payload TEXT, received_at REAL);
CREATE TABLE IF NOT EXISTS ledger(
  txn_id TEXT PRIMARY KEY, amount REAL, created_at REAL);
CREATE TABLE IF NOT EXISTS anomalies(
  id INTEGER PRIMARY KEY AUTOINCREMENT, txn_id TEXT, kind TEXT, detail TEXT, at REAL);
"""

def connect(path=":memory:"):
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db
