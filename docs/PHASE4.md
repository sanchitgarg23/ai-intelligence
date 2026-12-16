# Phase 4: the team of five

| Agent | Tools | Job |
|---|---|---|
| Commander | none | plans, ranks causes, sends questions, gives the answer |
| Logs | search_logs, get_service_health | which errors appeared |
| Metrics | query_metric, get_db_activity | which numbers changed |
| Code | list_releases, get_release_diff, read_source | what was changed |
| Skeptic | all read tools | tries to disprove the leading cause |

Logs, Metrics and Code run at the same time and cannot see each other. If the Skeptic does not support the
leader, the Commander asks more questions, at most twice.

## Commands

    python run.py investigate <incident id> --mode team
    python run.py compare <incident id>
    python run.py trace <incident id>-team-1
    python run.py practice --mode team --run 2

## Rules enforced in code

- Each agent is refused tools it does not own.
- The whole team shares the same budget as the single agent (24 tool calls, 300,000 tokens). Phase 3 used
  12 and 120,000; this was too small for a team, so it was raised for both and the single agent is rerun.
- At most 2 extra rounds, and a time limit (TEAM_TIME_LIMIT_SECONDS).
- A cause the Skeptic rejected cannot be given as the final answer. With "not_proven" the Commander is told
  to answer "unknown" if no cause has direct evidence; code does not force that.
- The Skeptic must run 2 new tool calls, or it cannot say "supported".
- If one agent fails, the others continue and the answer lists the missing part. A usage limit or a broken
  seal stops everything.

## What changed after the first practice run

The first version got 3 of 10 right (single agent: 10 of 10) and answered "unknown" 7 times. One round of
general changes followed: investigators 4 -> 5 tool calls, Skeptic 3 -> 5, investigators told to cover
different areas first, the Skeptic told that a missing detail is not a rejection, and "weak evidence"
defined for the Commander. The total budget and the single agent did not change.

## Ideas you should be able to explain

- **LangGraph**: you describe the steps as a graph; it runs steps that do not depend on each other at the
  same time and passes a shared state between them.
- **Independent investigators**: agents that see each other's conclusions tend to agree. Hiding them in the
  first round keeps three separate opinions.
- **Skeptic**: it has to produce new evidence against the leader, not an opinion.
- **Fairness**: same model, same snapshot, same total budget. Otherwise a win could come from spending more.
