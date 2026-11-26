"""Each scenario = deliveries (logical time offset, payload) + optional provider truth
for the status-fetch fallback + the expected end state (the deterministic grader)."""
from dataclasses import dataclass, field
from typing import Optional

def cb(txn, status, cid, amount=100.0, key=None, **extra):
    p = {"decentro_txn_id": txn, "transaction_status": status,
         "callback_txn_id": cid, "amount": amount}
    if key: p["original_callback_txn_id"] = key
    p.update(extra); return p

@dataclass
class Scenario:
    name: str
    txn: str
    deliveries: list                      # [(t_seconds, payload)]
    expect_status: str
    expect_ledger_rows: int
    provider_truth: Optional[str] = None  # what Get Transaction Status would say
    reconcile_at: Optional[float] = None  # when the fallback job runs
    expect_anomalies: int = 0
    expect_http: list = field(default_factory=list)  # optional per-delivery codes

def all_scenarios():
    S = []
    S.append(Scenario("happy_success", "t1", [(1, cb("t1","SUCCESS","c1"))], "SUCCESS", 1))
    S.append(Scenario("happy_failure", "t2", [(1, cb("t2","FAILURE","c2"))], "FAILURE", 0))
    S.append(Scenario("retrigger_x3_same_key", "t3",
        [(1, cb("t3","SUCCESS","c3a",key="K3")), (30, cb("t3","SUCCESS","c3b",key="K3")),
         (90, cb("t3","SUCCESS","c3c",key="K3")), (210, cb("t3","SUCCESS","c3d",key="K3"))],
        "SUCCESS", 1))
    S.append(Scenario("duplicate_new_key_same_status", "t4",
        [(1, cb("t4","SUCCESS","c4a")), (2, cb("t4","SUCCESS","c4b"))], "SUCCESS", 1))
    S.append(Scenario("out_of_order_stale_after_final", "t6",
        [(1, cb("t6","SUCCESS","c6a")), (2, cb("t6","FAILURE","c6b"))], "SUCCESS", 1, expect_anomalies=1))
    S.append(Scenario("conflicting_finals_failure_first", "t7",
        [(1, cb("t7","FAILURE","c7a")), (2, cb("t7","SUCCESS","c7b"))], "FAILURE", 0, expect_anomalies=1))
    S.append(Scenario("lost_callback_fallback_success", "t8", [], "SUCCESS", 1,
        provider_truth="Success", reconcile_at=300))
    S.append(Scenario("lost_callback_fallback_failure", "t9", [], "FAILURE", 0,
        provider_truth="Failure", reconcile_at=300))
    S.append(Scenario("lost_callback_provider_unknown", "t10", [], "PENDING", 0,
        provider_truth="Unknown", reconcile_at=300))
    S.append(Scenario("callback_arrives_then_fallback_noop", "t11",
        [(1, cb("t11","SUCCESS","c11"))], "SUCCESS", 1, provider_truth="Success", reconcile_at=300))
    S.append(Scenario("misspelled_original_key_field", "t12",
        [(1, {"decentro_txn_id":"t12","transaction_status":"SUCCESS","orginal_callback_txn_id":"K12","amount":50}),
         (30, {"decentro_txn_id":"t12","transaction_status":"SUCCESS","orginal_callback_txn_id":"K12","amount":50})],
        "SUCCESS", 1))
    S.append(Scenario("malformed_payload_rejected", "t13",
        [(1, {"transaction_status":"SUCCESS"})], "MISSING", 0, expect_http=[400]))
    S.append(Scenario("unknown_status_value_rejected", "t14",
        [(1, cb("t14","BANANA","c14"))], "MISSING", 0, expect_http=[400]))
    S.append(Scenario("lowercase_status_normalized", "t15",
        [(1, cb("t15","success","c15"))], "SUCCESS", 1))
    S.append(Scenario("fallback_then_late_retry", "t16",
        [(400, cb("t16","SUCCESS","c16"))], "SUCCESS", 1,
        provider_truth="Success", reconcile_at=300))
    S.append(Scenario("fallback_failure_then_late_success", "t17",
        [(400, cb("t17","SUCCESS","c17"))], "FAILURE", 0,
        provider_truth="Failure", reconcile_at=300, expect_anomalies=1))
    return S
