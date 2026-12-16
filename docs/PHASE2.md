# Phase 2: the break-it lab

The lab breaks the running shop in one of ten ways and stores the true answer where the investigators
cannot look (`lab/answers/`). **Do not open `lab/` while you are testing yourself.**

## Commands

| Command | What it does |
|---|---|
| `python run.py break --random` | resets, breaks the shop with a random practice incident, prints only an incident id |
| `python run.py break --fault <id> --version A` | a chosen one (this tells you the answer) |
| `python run.py reveal <incident id>` | the true cause, service, start time and correct fix |
| `python run.py check-faults` | proves all ten (30 to 45 minutes; it resets the shop again and again) |

`break` always starts with a reset, so anything you changed in `shop-repo` is thrown away.

## Ideas you should be able to explain

- **Fault injection**: breaking a system on purpose, so you know the right answer and can grade an
  investigation honestly.
- **False clue (version B)**: a harmless release goes out shortly before the fault, so "blame the latest
  change" is not enough.
- **Noise (version C)**: an unrelated service prints harmless warnings, as real systems do.
- **Seed**: every random choice (timing, traffic, product) comes from a fixed number, so an incident can
  be recreated. Practice and test incidents use different seeds, so tuning on one does not train on the other.
- **Rollback is not always the cure**: half of the incidents have no bad release, and the check proves that
  rolling back does not help them.
- **N+1 query**: one database query per item instead of one for all items; fine with 2 items, slow with 20.
- **Connection leak**: connections are borrowed and never returned, until none are left.
- **Lock**: an open transaction keeps rows reserved, so everyone else who wants them has to wait.
- **Rate limit (token bucket)**: tokens refill at a steady rate and each request takes one; without a token
  the request is turned away at once, so the ones let in are still fast.

## Honest simplifications

- Three "expensive" database operations wait a fixed time (`pg_sleep`, in `platform/db/init.sql`) in place
  of real heavy work, so the shop has the same capacity on every laptop. The faults, errors, logs and
  numbers they produce are real.
- The noise warnings are written on purpose. They are background clutter, not part of any fault.
- Tested on macOS only.

## A bug the lab found

After a traffic overload the shop stayed broken even with the rate limit on: its HTTP library
(httpcore 1.0.9) lost connection slots when requests timed out while queuing. Outgoing calls now never
queue (`client_limits` in `platform/shoplib/web.py`); each still has its own timeout.

## Test it yourself

See the steps in the README.
