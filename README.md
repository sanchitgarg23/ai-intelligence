# AI Incident Team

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
