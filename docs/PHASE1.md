# Phase 1: the shop

## How one checkout flows

load generator → shop → inventory (reserve stock) → payments → mock provider (primary).
If payment fails, the shop asks inventory to give the stock back. Every attempt is saved as an order.

## Commands

| Command | What it does |
|---|---|
| `python run.py up` / `down` | start / stop everything (data is kept) |
| `python run.py reset` | empty database, original code, no logs or incidents |
| `python run.py status` | containers, success rate, alerts, releases |
| `python run.py logs` | JSON logs; `--request <id>`, `--service shop`, `-n 100`, `-f` |
| `python run.py deploy -m "message"` | release your edits in `shop-repo/`, restarting only that service |
| `python run.py rollback <service>` | go back to the previous release; `--to rel-0002` for a specific one |
| `python run.py test` / `test --live` | unit tests / tests against the running shop |

## Test it yourself

1. `python run.py up`, open http://localhost:8080. After about 30 seconds: success above 99%, "No alert".
2. `python run.py logs` prints recent lines and suggests a `--request` command. Run it: you see the same
   request id in `shop`, `inventory`, `payments` and `provider-primary`.
3. Leave it for 5 minutes. The banner stays "No alert" and the Incidents table stays empty.
4. In Docker Desktop, stop the container `incident-team-payments-1`. Success drops within seconds and a red
   alert appears after about 35–45 seconds. It names only the symptom, never the cause.
5. `python run.py reset`. After about 30 seconds the page is healthy and the incident list is empty.

Deploy and rollback (extra):

1. In `shop-repo/payments/settings.py` set `PROVIDER_TIMEOUT_SECONDS = 1.5`.
2. `python run.py deploy -m "Tune provider timeout"` — only `payments` restarts, a new release appears.
3. `python run.py rollback payments` — the value is 2.0 again, recorded as another release.

## Ideas you should be able to explain

- **Request id**: one id is created per checkout and passed along in a header, so its log lines can be
  collected from every service.
- **Connection pool**: each service may hold only 5 database connections and must give them back.
  A leak therefore shows up quickly as "5 of 5 in use".
- **Prometheus**: every 2 seconds it collects numbers from each service and keeps their history.
- **p95**: 95% of checkouts were faster than this. It shows the slow ones that an average hides.
- **Customer-side measurement**: success is counted by the load generator, not by the shop, so a dead shop
  still shows up as failures.
- **Alert with a hold time**: the trouble must last 30 seconds, so a 3-second restart does not raise it.
- **Releases and rollback**: each deploy is a Git commit with its diff recorded. A rollback is a new release
  with old code, so history is never rewritten.
- **Seeded randomness**: the same seed produces the same sequence of customers, so runs can be compared.
- **Separate shop-repo**: it holds only the code that can be released, so later the agents can read its
  history without seeing the project's test machinery.

## Limits of this phase

- Tested on macOS only. The commands avoid OS-specific features, but Windows and Linux are untested.
- The database is on your laptop and the payment providers are fakes.
- Nothing switches to the backup provider yet; that action belongs to Phase 5.
