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

A small shop is broken on purpose, a team of AI agents looks for the cause, a human approves the fix,
and a scorer checks the answer. **Built so far: Phase 1 (the shop), Phase 2 (the break-it lab), Phase 3 (one agent alone), Phase 4 (the team), Phase 5 (approve and recover) and Phase 6 (evaluation).**

Needs Docker Desktop (running), Python 3.12+ and Git.

```bash
python run.py up
```

Then open http://localhost:8080. If you ran an older version of this project, use `python run.py reset` instead.

- [docs/PHASE1.md](docs/PHASE1.md): the shop and how to test it
- [docs/PHASE2.md](docs/PHASE2.md): the fault lab
- [docs/PHASE3.md](docs/PHASE3.md): the single agent and how to test it
- [docs/PHASE4.md](docs/PHASE4.md): the team of five agents
- [docs/PHASE5.md](docs/PHASE5.md): approval, actions and recovery
- [EVALUATION.md](EVALUATION.md): scoring rules; `python run.py eval --resume`, then `python run.py report`

## Test Phase 2 yourself

1. `python run.py check-faults` (30 to 45 minutes). All tests pass. Run it a second time.
2. `python run.py break --random`. Wait for the incident id, then find the cause yourself from the status
   page, `python run.py logs` and the releases (`git -C shop-repo log -p`).
3. Write your guess down, then `python run.py reveal <incident id>`.
4. Do this for three incidents.
5. `git -C shop-repo log --oneline` after a few of them: no commit message gives an answer away.
6. `python run.py reset` to return to a healthy shop.
