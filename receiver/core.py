"""Callback-handling core: idempotent, forward-only, exactly-once ledger.

Status model (from Decentro's public payout docs, as I read them):
  callback transaction_status: SUCCESS | FAILURE   (final)
  Get Transaction Status:      Success | Failure | Pending | Unknown
PENDING is our own internal 'not yet final' state.
"""
import json
from typing import Callable, Optional

FINAL = {"SUCCESS", "FAILURE"}
NORMALIZE = {"success": "SUCCESS", "failure": "FAILURE", "failed": "FAILURE",
             "pending": "PENDING", "unknown": "PENDING"}  # UNKNOWN is NOT final

class BadPayload(ValueError):
    pass

def parse(payload: dict):
    """Returns (txn_id, status, dedupe_key, amount). Tolerates the docs' known
    'orginal_callback_txn_id' misspelling."""
    if not isinstance(payload, dict):
        raise BadPayload("payload must be a JSON object")
    txn = payload.get("decentro_txn_id")
    raw = payload.get("transaction_status")
    if not txn or not isinstance(txn, str):
        raise BadPayload("missing decentro_txn_id")
    status = NORMALIZE.get(str(raw).strip().lower()) if raw is not None else None
    if status is None:
        raise BadPayload(f"unknown transaction_status: {raw!r}")
    key = (payload.get("original_callback_txn_id")
           or payload.get("orginal_callback_txn_id")
           or payload.get("callback_txn_id")
           or f"{txn}:{status}")
    amount = payload.get("amount", 0) or 0
    return txn, status, str(key), float(amount)

def handle_callback(db, payload: dict, now: float) -> dict:
    """Apply one callback. Safe to call any number of times, in any order."""
    txn, status, key, amount = parse(payload)
    cur = db.cursor()
    # 1) dedupe: PK constraint decides, so concurrent retriggers can't both pass
    try:
        cur.execute("INSERT INTO callbacks_seen VALUES (?,?,?,?)",
                    (key, txn, json.dumps(payload), now))
    except Exception:  # sqlite3.IntegrityError
        db.rollback()
        return {"result": "duplicate", "txn_id": txn}
    cur.execute("INSERT OR IGNORE INTO transactions VALUES (?,?,?,?)",
                (txn, "PENDING", None, now))
    current = cur.execute("SELECT status FROM transactions WHERE txn_id=?", (txn,)).fetchone()["status"]
    out = {"result": "applied", "txn_id": txn}
    # 2) forward-only state machine
    if current in FINAL:
        if status in FINAL and status != current:
            cur.execute("INSERT INTO anomalies(txn_id,kind,detail,at) VALUES (?,?,?,?)",
                        (txn, "conflicting_final", f"{current}->{status}", now))
            out["result"] = "conflict_ignored"
        else:
            out["result"] = "stale_ignored"
    elif status in FINAL:
        cur.execute("UPDATE transactions SET status=?, final_at=? WHERE txn_id=?", (status, now, txn))
        # 3) exactly-once ledger: PK on txn_id makes a second insert a no-op
        if status == "SUCCESS":
            cur.execute("INSERT OR IGNORE INTO ledger VALUES (?,?,?)", (txn, amount, now))
    db.commit()
    return out

def reconcile(db, txn_id: str, fetch_status: Callable[[str], str], now: float) -> Optional[str]:
    """Fallback: ask the provider (Get Transaction Status) about a txn whose callback
    never arrived. Reuses handle_callback so the same guarantees apply."""
    db.execute("INSERT OR IGNORE INTO transactions VALUES (?,?,?,?)", (txn_id, "PENDING", None, now))
    db.commit()
    row = db.execute("SELECT status FROM transactions WHERE txn_id=?", (txn_id,)).fetchone()
    if row and row["status"] in FINAL:
        return row["status"]
    st = NORMALIZE.get(str(fetch_status(txn_id)).lower(), "PENDING")
    if st in FINAL:
        handle_callback(db, {"decentro_txn_id": txn_id, "transaction_status": st,
                             "callback_txn_id": f"reconcile:{txn_id}"}, now)
    return st
