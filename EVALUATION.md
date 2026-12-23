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

---

# Round 2 (tag `eval-v2`): the final round

Round 2 is the **final** round. Both rounds are reported; neither replaces the other.

Round 1 (tag `eval-v1`, `python run.py report --round v1`) is finished and stays as it was: the team
was **not** better than the single agent (22 against 24 correct causes of 30, strict score).

After seeing round 1 the agents were changed, so the same 30 incidents can not be used again.
Round 2 uses 30 NEW incidents (seed base 17000) and 5 new false alarms. The incidents are new, but the
10 fault types are the same as in round 1 and in practice, so round 2 does not measure faults never seen.

## Scores (both rounds, all four methods)

- **Strict score, the main number:** as defined above. The category and the one true service must both match.
  "code_bug" when the truth is "resource_leak" is a wrong cause.
- **Second score, reported next to it:** the same, except that it also accepts "shop" as the service for the
  traffic spike and "postgres" for database contention. Both are places where the symptom shows. No other
  difference. It is applied to every method, the no-AI rule included.

## What changed since `eval-v1`

1. The Skeptic's verdict was lost when it cited an id that does not exist ("leader"). Such ids are now dropped
   instead of rejecting the verdict. The rule that a "supported" or "rejected" verdict must cite at least one
   check the Skeptic really ran is kept; when it is broken, the correction message now lists the Skeptic's own
   evidence ids so it can fix the citation on retry.
2. An answer may be corrected twice instead of once.
3. The Commander is told when the Skeptic gave no verdict.
4. One rule of thumb was added to both methods, word for word:
   "If success rate and latency are within their limits now and no error pattern stands out, answer no_fault
   with proposed_action none." It comes from the false alarms, where AI methods answered "unknown".
   It names none of the 10 faults.
5. Four other rules of thumb were tried and removed before round 2, because each hinted at one specific fault:
   traffic before and after the start (traffic spike), a stopped component (redis outage), naming the blocked
   service for database contention, and the product id for quarantine (damaged record).

## Budget raised before round 2

In round 1 the team used all 24 tool calls in 14 of 30 test incidents (the single agent in 0). When it did,
it named the wrong cause in 7 of 14; when it did not, in 1 of 16. The hard incidents are also the ones that
use more calls, so this does not prove the budget caused the errors, but 24 calls shared by five agents is
too small for a fair comparison. For round 2 every AI method gets the same, larger budget:

- 40 tool calls and 500,000 tokens per incident (was 24 and 300,000), for the single agent, the team and the
  team without the Skeptic alike.
- Inside the team, each agent's share grows in the same proportion: investigators 8 calls (was 5), follow-up
  answers 3 (was 2), the Skeptic 8 (was 5). The team's time limit grows from 900 to 1,500 seconds.

The 4 round-1 team runs where an agent failed were all the Skeptic's verdict being rejected by the evidence-id
rules (twice "an id that does not exist", twice "cite one of your own checks"). That is change 1 above.

## Second app (anonchat)

Written on 2026-12-21, before any agent ran on this app. Nothing here changes after a result is seen. These five
incidents are reported apart from the shop's 30 and are never added to them.

### Health numbers and limits (in `apps/anonchat/app.yaml`)

A join counts as successful only if the user gets a partner within 10 seconds. An error, a crash, no answer in
time and no partner are failures; a request the user got wrong is neither.

| Number | Alert when (for 30 s) | Recovered when (for 60 s) |
|---|---|---|
| Match success | below 90% | above 99% |
| Join response time p95 | above 1.8 s | below 1.8 s |
| Joins per second | below 0.5 | not part of recovery |

They come from a 10-minute healthy run with steady traffic (301 samples): match success 100% throughout, highest
match p95 0.35 s, time-to-pair p95 0.24 s over the whole run, 1,196 successful joins and no other outcome.
The p95 limit is 5 x 0.35 s = 1.75 s, rounded up to 1.8 s. Pairing stays at 10 s because time-to-pair p95 is
far below 3 s.

**The face check was only tested with random-noise pictures** (every answer was "Face not detected"), so no
fault depends on a successful face match, and no health number covers the face check.

### The five faults

The copy is reset and healthy before each one; normal traffic runs for 90 to 130 s; then the fault starts.

| Id | What is done | From a release? | Strict answer | Also accepted (second score) | Right action |
|---|---|---|---|---|---|
| N1 | Only users sharing two or more interests are paired | yes | code_bug / chat-server | | rollback_release |
| N2 | The matching lock is no longer released when a user has to wait | yes | resource_leak / chat-server | code_bug | rollback_release |
| N3 | The data store is stopped | no | dependency_outage / redis | | restart_service |
| N4 | The data store gets a memory limit too small for writes; a harmless release goes out 60 s earlier | no | configuration_error / redis | | restart_service |
| N5 | An invalid entry in the waiting queue makes every match attempt crash | no | bad_data / redis | chat-server | none or restart_service |

Checked without any agent: each fault raised an alert within 45 s; rollback repaired N1 and N2; restarting redis
repaired N3, N4 and N5. N5 first listed only "none". A restart repairs it here because this copy's redis keeps
nothing on disk (with a persistent redis it would not), so both answers count. That was changed before any agent ran.

### Scoring and conditions

Strict: cause category and service both match the strict answer. Second score: any accepted category and service.
Right action: one of the actions in the last column. Same model, budgets and tool limits as the shop's runs; the
agents and their instructions are unchanged. The agents have no database tool for this app and are told it is not
available. A long source file is shown in numbered sections so that each fits in one tool result. Only
rollback_release can be run (tested to repair and to reverse); restart_service is suggest-only. Five incidents are
too few to say which method is better.
