# Phase 7: the dashboard and the CV

Goal: a stranger understands the project in two minutes. Nothing here changes agent behaviour, saved results or scores.

## What was built

| Piece | Where | Command |
|---|---|---|
| Dashboard with three views | `dashboard/` | `python run.py dashboard [incident id]` |
| Live incident: shop health, findings as they arrive, the Skeptic's challenge, approval buttons, recovery graph | `dashboard/live.py`, `dashboard/static/live.js` | (part of `dashboard`) |
| Replay: a saved real investigation, labelled as a recording; no key, no Docker | `lab/results/recordings/` | `python run.py record <incident id>` makes one |
| Results: read from the saved reports, with every figure linked to its incidents | `dashboard/results.py` | |
| Static site (Replay and Results only) for free hosting | `dashboard/site.py` | `python run.py build-site` |
| README, INTERVIEW.md | `README.md`, `docs/interview.template.md` | `python run.py readme`, `python run.py interview` |
| Tests in GitHub Actions, no key | `.github/workflows/tests.yml` | |
| Secret scan of the whole git history | `tools/secretscan.py` | `python run.py scan-secrets` |

The static site contains four files: `index.html`, `style.css`, `app.js` and `data.js`. There is no live script, no
request to any server and no approval code in it. `build-site` refuses to write a site that contains a key, an
answer file, a link to the internet, a request to an `/api/` address or a way to build HTML from text.
`.github/workflows/pages.yml` can publish it, but only when you start it by hand.

## You test

1. **A fresh clone.** Clone the repository into a new folder and follow only the README. `python run.py build-site`
   then opening `site/index.html` must work. With Docker running, `python run.py up`, `python run.py break --random`
   and `python run.py dashboard <id>` must work too.
2. **Replay offline.** Turn off Wi-Fi, open `site/index.html`, press Play. It must still play, and the yellow
   banner must say it is a recording.
3. **Keyboard.** In Replay press Tab to reach Play, Space to start, the arrow keys to step. Nothing needs a mouse.
4. **Phone.** Make the browser window narrow (or open it on a phone): one column, nothing cut off.
5. **Show a friend for two minutes.** They should be able to say what the project does and that the team was not
   better than one agent.
6. **Answer INTERVIEW.md aloud** without reading the answers.
7. **Check nothing was changed that should not be:** `git diff eval-v2 -- investigation evaluation recovery lab/faults.py lab/plan.py lab/incident.py EVALUATION.md` prints nothing.

## Record the demo GIF

Open Replay, press Play on the recording with the Skeptic's challenge, and record the window (for example with
the macOS screenshot tool, then convert to a GIF). Save it as `docs/demo.gif` and change the picture line in the
README from `docs/demo-placeholder.svg` to `docs/demo.gif`.

## CV lines (use only your real numbers)

The numbers are written for you in the README block at the top of the README (`python run.py readme`). Fill the
brackets from there; do not copy a number from memory. Suggested shape:

- Built a five-agent AI system that investigates failures in a microservice shop; it named the correct cause in
  [team strict, round 2] of 30 injected failures, against [single agent strict, round 2] for a single agent with the
  same budget and model.
- Designed a fault lab with 10 failure types, false clues and hidden answers, and measured what a Skeptic agent adds
  ([team] against [team without the Skeptic] on the strict score, round 2).
- Added human-approved recovery with a fixed action list and a tamper-evident audit log; [live recovered] of 10 live
  incidents returned to normal.

The team did not beat the single agent, so write that: "I tested whether several agents help, and here is when they
did not" is a strong interview answer.
