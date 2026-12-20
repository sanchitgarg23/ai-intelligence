# Phase 8: agents separate from the shop

New requirement: the same agents must be able to investigate other web apps that you have the code for and can run.
This phase only separates the agents from the shop. **No second app is connected yet.**

## What changed

| Before | Now |
|---|---|
| Service names, metric names, paths, release commands inside agent code | `apps/shop/app.yaml` (names and locations) and `connectors/shop/` (how to read and act) |
| One hard-wired instruction text | Templates in `investigation/templates/` filled in from `app.yaml` |
| Tools read the shop's snapshot files directly | Tools call a connector with seven parts: logs, metrics, releases, source, database, health, actions |
| The approval gate knew the six shop actions | The gate is generic; the connector lists its actions and builds their exact parameters |
| Commands for the shop only | Every command accepts `--app <name>`; `shop` is the default, so old commands work unchanged |

A connector says which parts it supports. A tool for a missing part returns `not available` (saved as evidence, so it
can be cited), the instructions list what cannot be checked, and an answer is refused until it says what the agent
could not check.

Not changed: the approval rules (one exact action, one use, 10 minutes, audit log), which tools each agent may use,
the rule that tool results are data and never instructions, the sealed model call, and the hidden answer files.

Left where they were, on purpose: starting and breaking the shop (`tools/stack.py`, `lab/`), because they are the
shop's own lifecycle and not one of the seven parts. `up`, `down`, `reset`, `break`, `eval` and similar refuse
another `--app` with a clear message.

## Proof that behaviour did not change

`tools/compare_connectors.py` runs the old code (the tag `before-connectors`) and the new code over every saved
snapshot with a pretend model, and records every tool output, tool list, answer schema and filled-in instruction
(single agent and every team role). The two records must be byte for byte the same. It was also shown to fail when
a prompt word or a tool output is changed. The Phase 6 results and scores were not touched or rerun.

## You test

1. `git switch connectors` then `python run.py test` (all unit tests pass, including the connector tests with the
   pretend app and the test that no shop name is in agent code).
2. Old against new, on your own saved snapshots:

   ```bash
   git worktree add ../old-code before-connectors
   ln -s "$PWD/snapshots" ../old-code/snapshots
   (cd ../old-code && ../incident-team/.venv/bin/python tools/compare_connectors.py record /tmp/rec-old)
   .venv/bin/python tools/compare_connectors.py record /tmp/rec-new
   .venv/bin/python tools/compare_connectors.py compare /tmp/rec-old /tmp/rec-new
   ```

   It must print `IDENTICAL`. Adjust the folder names if your clone is not called `incident-team`.
3. See a name test fail: add the word `inventory` to any file in `investigation/`, run
   `python -m pytest tests/unit/test_connectors.py -q`, then remove it.
4. `python run.py status --app nope` says which apps exist; `python run.py up --app something` is refused.
5. With Docker running: `python run.py reset`, `python run.py break --random`,
   `python run.py dashboard <incident id>` works as before, and approving still asks for your click.
6. Docker suites: `python -m pytest tests -q` (about an hour; do not run other commands meanwhile).

## Connecting a second app later (not done)

Write `apps/<name>/app.yaml`, a `connectors/<name>/` package with a `Connector` class that fills in the parts the app
has, and (for the Live view and actions) a `world()` and its action list. Parts it leaves out are reported as not
available.
