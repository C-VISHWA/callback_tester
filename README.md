# decentro-callback-tester

A small receiver for payment webhooks, plus a test rig that throws messy, realistic situations at it
(duplicates, out-of-order messages, callbacks that never show up) and checks that the money ends up right.

I read Decentro's public payout docs and noticed that a callback can be re-sent up to 3 times.
That made me wonder: what does a merchant's server have to do so that a retry never pays someone twice?
This repo is my attempt at answering that.

> **Not affiliated with Decentro.** I built this from their public API docs only. There is no real
> Decentro system, credential or data in here. The "provider" is a simulation I wrote.

## The problem, in plain words

When you pay someone, the bank can take a while to confirm. So the payment service says
"I'll call you back when it's done." That call is a webhook (or callback). In real life:

1. The same callback can arrive 2-4 times, because the sender retries when it isn't sure you got it.
2. Messages can arrive in a weird order (a SUCCESS and then a late FAILURE).
3. A callback can just never arrive.
4. Sometimes the message is garbage.

If the receiver is naive, case 1 means crediting ₹500 three times.

## What this does about it

| Situation | What happens |
|---|---|
| Same callback again | Ignored. A database primary key refuses the repeat, so there is no `if` that can be forgotten. |
| SUCCESS then FAILURE | First final status wins. The conflict is saved in an `anomalies` table so a human can look. |
| Callback never arrives | `reconcile()` asks "what happened to this payment?" (modelled on Get Transaction Status). |
| Provider answers "Unknown" | Treated as *not final*, so the payment stays pending. |
| Broken payload | 400 response and nothing is saved. Note: Decentro's docs say anything that isn't the correct acknowledgement gets retriggered (3 times total), so garbage may still be retried a few times. |
| Duplicate, but valid | Normal acknowledgement, so the sender stops retrying. |

The money part: the `ledger` table has `txn_id` as its primary key, so a second credit for the same
payment is physically impossible.

## Try it

    pip install -r requirements.txt
    python -m simulator.runner      # prints PASS/FAIL for each scenario
    pytest -q                       # same scenarios as tests

You should see 16 scenarios pass.

## How it's laid out

    receiver/
      store.py      database tables (the primary keys do most of the work)
      core.py       the logic: handle_callback() and reconcile()
      app.py        tiny Flask endpoint, POST /callback
    simulator/
      scenarios.py  each bad situation, written as data
      runner.py     replays a scenario on a fake clock, then checks the result
    tests/          pytest wrapper around the scenarios

Want to add a scenario? Copy one in `simulator/scenarios.py`, change the payloads and the expected
result, run `pytest`. That's it.

## What I found while building it

My own test caught a bug: if a callback was lost *and* the status check answered "Unknown", the payment
had no row at all and effectively vanished instead of showing as pending. `reconcile()` now creates the
row first. There's a scenario (`lost_callback_provider_unknown`) so it can't come back.

## What it can't do (being upfront)

- The provider is simulated. Real-world messiness will be different from what I imagined.
- The "300s" time-to-final number in the runner is just the fallback delay I chose, not real latency.
- It's SQLite in one process. The primary keys should make concurrent retries safe, but I haven't
  load-tested that.
- I picked `original_callback_txn_id` as the dedupe key based on my reading of the docs. I may be wrong.
- The acknowledgement body in `receiver/app.py` is a placeholder. Use the exact one from Decentro's docs.

## Next things I'd like to try

- Run real concurrent retries against it and see whether anything breaks.
- Add signature checking on incoming callbacks.
- Swap SQLite for Postgres and see what changes.

## A note on how I built it

I used an AI assistant (Claude) for a lot of the boilerplate and as a sounding board. I went through the
logic and the scenarios myself so I could explain every part, and I added scenarios of my own.

MIT licensed, do whatever you like with it.
