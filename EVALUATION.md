# Evaluation rules (written before any test result was seen)

## What is compared, on the same 30 test incidents

1. "Blame the latest release": no AI. It blames the service of the newest release and proposes undoing it.
2. The single agent.
3. The team of five.
4. The team without the Skeptic, to measure what the Skeptic adds.

Also 5 false alarms: the shop is healthy but an alert text claims a problem. The right answer is
"no fault, no action". They are reported separately and never counted among the 30.

Every AI method uses claude-haiku-5-5 through the Claude Code login, with the budget in
`evaluation/frozen.json`. Each method runs **once** per incident, because of plan limits.
The two team versions share their saved AI answers up to the point where the Skeptic would start, so the
difference between them comes from what happens after that point.

## Scoring, by normal code only

- **Correct cause** (the main number): the category AND the affected service both equal the true ones.
  Only one category and one service count, even where another could be argued for.
- The no-AI rule names no category. To be generous to it, it counts as correct when a release really was
  the cause and it blames that release's service.
- **Correct action:** the true action, on the true service or product where the action has one.
- **Wrong accusation:** a wrong cause, other than "unknown" or "no fault", with confidence 70 or more.
- **Unknown:** counted separately, never as correct.
- A run that ends without an accepted answer is scored as it stands.
- Tokens, cost, time and tool calls are averaged per incident.

## Live path

10 test incidents, one per fault type (version drawn with a fixed seed), are created again: break, team
investigates, its proposal is approved automatically through the same gate, recovery is measured by the
Phase 5 rules. A proposal that cannot run counts as not recovered.

## Promises

- Instructions, model, settings and budgets are frozen at the tag `eval-v1`. The run refuses to start if
  they differ.
- Answers are read only by the report, after all investigations are finished.
- Nothing is changed after seeing test results and then scored again on the same test.
- If the team is not better than the single agent, the report says so in its first paragraph.
- A program error found during the run may be fixed; the fix and what it affected are listed in the report.

## What the rehearsal showed (practice data only)

The agents answered "unknown" rather than "no fault" for a healthy shop. This was left unchanged.
