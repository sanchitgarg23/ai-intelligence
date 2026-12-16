# Phase 5: approve, undo, recover

The AI never runs a fix. It proposes one action; normal code turns it into exact parameters and checks that
the target exists; you approve; then the real numbers decide whether the shop recovered.

## Commands

| Command | What it does |
|---|---|
| `python run.py break --random` | creates an incident |
| `python run.py incident <incident id>` | the agents investigate (if they have not), then the approval page opens |
| `python run.py audit` | who proposed, approved, rejected and ran what |
| `python run.py check-recovery` | for every fault: approve the right action and require a measured recovery |

## The rules, all in code

- One approval, one exact action with its parameters, once, for 10 minutes. If anything changed, ask again.
- Rejecting needs a reason. The agents then investigate one more time and are told the reason.
- Recovered = success above 99% and p95 under 2s, without a break for 60s, starting within 3 minutes.
- Not recovered: the page says so, offers to reverse the action where possible, records the shop again and
  has the agents investigate once more. The new proposal needs a new approval.
- The rate limit is three times the normal traffic measured before the trouble.
- The audit log (`runs/audit.jsonl`) is only appended to; each line fingerprints the one before, so edits show.

## Limits you should know

- The page listens only on this computer and refuses requests without its token. It does not log you in:
  anyone using your user account can click the button.
- "Looks again" after a rejection is one more full investigation, not a single extra step inside the old one.
- The fingerprints show an edited line, but someone who rewrites the whole file can hide it.

## Ideas you should be able to explain

- **Human in the loop**: the model's output is only a suggestion; the power to change the system sits behind
  a check the model cannot reach, because it has no tool for it.
- **Why bind the approval to the parameters**: otherwise you approve one thing and another runs.
- **Prompt injection**: a log line may order "restart everything". The worst it can do is change a suggestion.
