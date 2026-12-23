# AI Incident Team

<!-- results:start (written by: python run.py readme) -->

**Round 2 is the final round. The team of five agents was not better than the single agent: it named the correct cause as often as one agent alone (26 against 26 of 30 test incidents; strict score means the right category and the single right service), and the team used 4.4 times the tokens.** Both ran on the same model with the same budget. Without the Skeptic the team got 20, and blaming the latest release with no AI got 15. Round 1 is reported below as well; nothing was changed in the code or the scores after round 2 was frozen.

### Both rounds (30 test incidents each, same model, same budget)

| Round | Method | Strict score (95% interval) | Second score | Tokens per incident |
|---|---|---|---|---|
| Round 1 | Blame the latest release (no AI) | 15 of 30 (33% to 67%) | 15 of 30 | 0 |
| Round 1 | Single agent | 24 of 30 (63% to 90%) | 27 of 30 | 66,304 |
| Round 1 | Team of five | 22 of 30 (56% to 86%) | 25 of 30 | 195,581 |
| Round 1 | Team without the Skeptic | 18 of 30 (42% to 75%) | 18 of 30 | 94,293 |
| Round 2 (final) | Blame the latest release (no AI) | 15 of 30 (33% to 67%) | 15 of 30 | 0 |
| Round 2 (final) | Single agent | 26 of 30 (70% to 95%) | 29 of 30 | 63,700 |
| Round 2 (final) | Team of five | 26 of 30 (70% to 95%) | 29 of 30 | 278,416 |
| Round 2 (final) | Team without the Skeptic | 20 of 30 (49% to 81%) | 21 of 30 | 138,678 |

The strict score is the main number. The second score also accepts the traffic-and-database answers named in `EVALUATION.md`; it was added after round 1 was seen and applied to every method and both rounds. Tokens are averaged over all 35 incidents of the round, the 5 false alarms included. Total tokens in round 2: single 2,229,494, team 9,744,551.

### Limit of the answer key

For database contention the key names the service that suffers, but the lock sits in the database. The strict score rejects an answer that found the lock, named the session and proposed the right fix because it named the database. So the strict score understates the AI methods on this kind of incident, and the second score shows by how much. These are the answers the strict score rejects and the second accepts, read from the saved scores:

- Round 1, single agent: 3 of 30 test incidents: the key says 'database_contention / inventory', the answer says 'database_contention / postgres' (3x).
- Round 1, team of five: 3 of 30 test incidents: the key says 'database_contention / inventory', the answer says 'database_contention / postgres' (3x).
- Round 2 (final), single agent: 3 of 30 test incidents: the key says 'database_contention / inventory', the answer says 'database_contention / postgres' (3x).
- Round 2 (final), team of five: 3 of 30 test incidents: the key says 'database_contention / inventory', the answer says 'database_contention / postgres' (3x).

### False alarms (5 healthy shops per round)

| Round | Method | Said no fault | Said unknown | Accused a service | Proposed an action |
|---|---|---|---|---|---|
| Round 1 | Blame the latest release (no AI) | 0 of 5 | 0 of 5 | 5 of 5 | 5 of 5 |
| Round 1 | Single agent | 2 of 5 | 3 of 5 | 0 of 5 | 0 of 5 |
| Round 1 | Team of five | 0 of 5 | 5 of 5 | 0 of 5 | 0 of 5 |
| Round 1 | Team without the Skeptic | 0 of 5 | 5 of 5 | 0 of 5 | 0 of 5 |
| Round 2 (final) | Blame the latest release (no AI) | 0 of 5 | 0 of 5 | 5 of 5 | 5 of 5 |
| Round 2 (final) | Single agent | 5 of 5 | 0 of 5 | 0 of 5 | 0 of 5 |
| Round 2 (final) | Team of five | 0 of 5 | 5 of 5 | 0 of 5 | 0 of 5 |
| Round 2 (final) | Team without the Skeptic | 0 of 5 | 5 of 5 | 0 of 5 | 0 of 5 |

In round 2 the difference is in how they say it: the single agent said "no fault" 5 times and the team 0 times. The team answered "unknown" instead (see the table). Together they proposed 0 actions on a healthy shop.

Full tables, every incident and the explained failures: [lab/results/REPORT.md](lab/results/REPORT.md) (round 1) and [lab/results/v2/REPORT.md](lab/results/v2/REPORT.md) (round 2).

<!-- results:end -->

## What it does

A small online shop runs on your laptop and is broken on purpose, one of 10 hidden fault types at a time. A team of five AI agents (a Commander, Logs, Metrics and Code investigators, and a Skeptic that tries to disprove the leading cause) reads the logs, metrics and code history and names the cause with evidence. A person approves one fix from a fixed list, rules decide whether the shop recovered, and a scorer compares the answer with the hidden truth. **The faults are created in a small test shop on a laptop, never in production.**

## Demo

![Demo placeholder: the Skeptic rejects the team's first leader and the answer changes](docs/demo-placeholder.svg)

The GIF is a placeholder until you record one (see [docs/PHASE7.md](docs/PHASE7.md)). You can watch the same thing yourself: build the site below and open **Replay**.

## How it fits together

```mermaid
flowchart LR
  subgraph shop["Small test shop (Docker Compose, on a laptop)"]
    L[load generator] --> S[shop]
    S --> I[inventory]
    S --> P[payments] --> PP[provider-primary]
    P -.spare.-> PB[provider-backup]
    S --> DB[(postgres)]
    S --> R[(redis)]
    M[monitor and Prometheus] -.watch.-> S
  end
  F[fault lab: breaks it on purpose] --> shop
  shop --> SN[snapshot: logs, metrics, releases, code]
  SN --> T[Commander, Logs, Metrics, Code, Skeptic]
  T --> A[answer with evidence ids]
  A --> G[gate: fixed actions, one human approval, audit log]
  G --> shop
  A --> SC[scorer: opens the hidden answer last]
  SC --> RES[lab/results] --> D[dashboard: Live, Replay, Results]
```

### Agents are separate from the app (connectors)

The agents, their tools and the approval gate never touch the shop directly. They use one **connector interface**
with seven parts: logs, metrics, releases, source code, database, health and actions. The shop is the first
connector (`connectors/shop/`); everything that names its services, metrics and paths is in `apps/shop/app.yaml`,
and the agent instructions are templates filled in from that file. A connector says which parts it has. If a part
is missing, its tool returns "not available" and the agent has to say what it could not check. A test fails if a
shop name appears in agent code. **Only the shop is connected today**; a second app is not built yet. See
[docs/PHASE8.md](docs/PHASE8.md).

## Run it

**Look first** (Python 3.12+ only; no Docker, no key, works offline):

```bash
python run.py build-site
```

Then open `site/index.html` in a browser. **Replay** plays a saved real investigation and is labelled as a recording. **Results** reads the saved reports in `lab/results/`. The build refuses to produce a site that contains a key, an answer file or any way to run an action.

**The full lab** (needs Docker Desktop running, Git, and a Claude Code login for the AI; no API key is used):

```bash
python run.py up
python run.py claude-login
python run.py break --random
python run.py dashboard <incident id printed by the previous command>
```

`dashboard` opens the **Live incident** view: shop health, the agents' findings as they arrive, the Skeptic's challenge, the approval buttons and the recovery graph. Starting the investigation uses your Claude plan, and nothing runs on the shop until you click Approve. Only practice incidents can be opened this way; the 30 test incidents stay closed. To check your own copy:

```bash
python run.py test
python run.py scan-secrets
```

`python run.py readme` and `python run.py interview` rewrite the generated numbers from `lab/results/`; never edit them by hand.

## Main design decisions

- **The model is sealed.** Each call is a fresh `claude -p` in an empty folder with no tools, no MCP, no memory or hooks, and no API key, and it is refused if that cannot be verified. See question 3 and 12 in [INTERVIEW.md](INTERVIEW.md).
- **The agents do not know which app they are looking at.** They reach it only through the connector interface, and the shop's names live in `apps/shop/app.yaml`. A test enforces this.
- **Agents can only read.** They use a few read-only tools on a recorded snapshot. Every claim cites an evidence id that links to the raw result.
- **Actions go through a gate.** The AI never writes a command: code builds a proposal from a fixed list, one person approves that exact action once, and every step goes into a hash-chained audit log. Recovery is decided by rules, not by AI.
- **The test is frozen before it runs.** The code is tagged in git before the test incidents are investigated, the runner refuses to continue if it changed, and the scorer opens the hidden answers only after every investigation is finished ([EVALUATION.md](EVALUATION.md)).
- **Numbers are never typed.** The headline above, the dashboard and INTERVIEW.md are written from the saved score files, and tests fail if they drift.
- **A strict score is the main number**, with a second score reported next to it, because the answer key has a known limit (shown above).

## Limits

- One small synthetic shop and 10 fault types that I wrote; the results do not say how this would do in production.
- 30 incidents per round, one run per incident, one model. The intervals above show how much that can tell you.
- The answer key accepts one service per incident, which understates the AI answers for database contention.
- The team costs several times the tokens of one agent and did not score higher.
- Built and tested on macOS. The continuous-integration workflow in `.github/workflows/` runs on every push and is green on `main`.
- Two apps are connected: the shop (30 test incidents) and a second chat app (5 incidents, reported apart and too few to rank the methods). The second app runs from a copy outside this repo and its health is only watched while a fault or evaluation runs. Starting, breaking and evaluating an app work for those two only; `--app <name>` is accepted by every command, with `shop` as the default.
- The agents cannot read a data store's own settings (for example Redis `CONFIG GET maxmemory`), so on the second app's memory-limit fault both methods answered "unknown" for the cause.
- Two tests failed once in a full run of all suites and then passed 3 of 3 on rerun, and I did not find why: the cheat test (the sealed model asked for a tool and was refused, which the test counts as a failure) and the live recovery test for one of the shop faults (a 3-second timeout reading the status page). I changed nothing for either, so they may fail again.
- The static site shows saved recordings of test incidents; the live view only runs locally.

## What I would do next

Repeat each incident several times to measure run-to-run variation, add many more incidents and fault types, try other models, make the key accept a set of services, test a cheaper team, and replay real incident data. The longer version is in [INTERVIEW.md](INTERVIEW.md).

## More

- [INTERVIEW.md](INTERVIEW.md): 15 hard questions about this project, with answers from the code and results
- [EVALUATION.md](EVALUATION.md): the scoring rules, written before any test result was seen
- [docs/PHASE1.md](docs/PHASE1.md) the shop · [docs/PHASE2.md](docs/PHASE2.md) the fault lab · [docs/PHASE3.md](docs/PHASE3.md) the single agent · [docs/PHASE4.md](docs/PHASE4.md) the team · [docs/PHASE5.md](docs/PHASE5.md) approve and recover · [docs/PHASE7.md](docs/PHASE7.md) the dashboard and how to test it · [docs/PHASE8.md](docs/PHASE8.md) connectors
