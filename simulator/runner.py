"""Replays a scenario against the real Flask app via its test client, on a
logical clock (no sleeping), then grades the resulting DB state."""
import statistics
from receiver import store, core
from receiver.app import create_app
from .scenarios import all_scenarios

def run(s):
    db = store.connect()
    t = {"now": 0.0}
    app = create_app(db, clock=lambda: t["now"]); c = app.test_client()
    codes = []
    events = [(at, "cb", p) for at, p in s.deliveries]
    if s.reconcile_at is not None: events.append((s.reconcile_at, "recon", None))
    for at, kind, p in sorted(events, key=lambda e: e[0]):
        t["now"] = at
        if kind == "cb": codes.append(c.post("/callback", json=p).status_code)
        else: core.reconcile(db, s.txn, lambda _id: s.provider_truth, at)
    row = db.execute("SELECT status, final_at FROM transactions WHERE txn_id=?", (s.txn,)).fetchone()
    status = row["status"] if row else "MISSING"
    ledger = db.execute("SELECT COUNT(*) n FROM ledger WHERE txn_id=?", (s.txn,)).fetchone()["n"]
    anomalies = db.execute("SELECT COUNT(*) n FROM anomalies WHERE txn_id=?", (s.txn,)).fetchone()["n"]
    checks = {
        "final_status": status == s.expect_status,
        "ledger_exactly_once": ledger == s.expect_ledger_rows,
        "anomalies": anomalies == s.expect_anomalies,
        "no_5xx": all(c_ < 500 for c_ in codes),
        "http_codes": (codes == s.expect_http) if s.expect_http else True,
    }
    ttf = row["final_at"] if row and row["final_at"] is not None else None
    return {"name": s.name, "passed": all(checks.values()), "checks": checks, "time_to_final_s": ttf}

def run_all():
    res = [run(s) for s in all_scenarios()]
    ttfs = sorted(r["time_to_final_s"] for r in res if r["time_to_final_s"] is not None)
    p95 = ttfs[min(len(ttfs)-1, int(0.95*len(ttfs)))] if ttfs else None
    return res, {"passed": sum(r["passed"] for r in res), "total": len(res),
                 "p50_ttf_s": statistics.median(ttfs) if ttfs else None, "p95_ttf_s": p95}

if __name__ == "__main__":
    res, m = run_all()
    for r in res:
        print(("PASS" if r["passed"] else "FAIL"), r["name"],
              "" if r["passed"] else {k:v for k,v in r["checks"].items() if not v})
    print(m)
