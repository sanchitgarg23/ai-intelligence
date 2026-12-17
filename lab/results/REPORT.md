# Evaluation report

**The team was not better than the single agent.** It named the correct cause less often than one agent alone (22 against 24, of 30 test incidents, with the same model and budget). The simple rule got 15 and the team without the Skeptic 18. Each method ran once per incident.

## Results

| Method | Correct cause (95% Wilson) | Second score | Correct action | Wrong accusation | Unknown |
|---|---|---|---|---|---|
| Blame the latest release (no AI) | 15 of 30 (33% to 67%) | 15 of 30 | 15 of 30 | 15 of 30 | 0 of 30 |
| Single agent | 24 of 30 (63% to 90%) | 27 of 30 | 27 of 30 | 3 of 30 | 3 of 30 |
| Team of five | 22 of 30 (56% to 86%) | 25 of 30 | 25 of 30 | 0 of 30 | 4 of 30 |
| Team without the Skeptic | 18 of 30 (42% to 75%) | 18 of 30 | 18 of 30 | 0 of 30 | 12 of 30 |

## Correct cause by fault type

| Fault | Truth | Blame the latest release (no AI) | Single agent | Team of five | Team without the Skeptic |
|---|---|---|---|---|---|
| F01 | resource_leak / payments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F02 | inefficient_code / shop | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F03 | configuration_error / payments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F04 | configuration_error / shop | 3 of 3 | 3 of 3 | 3 of 3 | 2 of 3 |
| F05 | resource_leak / inventory | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F06 | capacity_overload / inventory | 0 of 3 | 1 of 3 | 1 of 3 | 0 of 3 |
| F07 | dependency_outage / redis | 0 of 3 | 3 of 3 | 0 of 3 | 0 of 3 |
| F08 | database_contention / inventory | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 3 |
| F09 | external_dependency_degraded / provider-primary | 0 of 3 | 3 of 3 | 3 of 3 | 2 of 3 |
| F10 | bad_data / inventory | 0 of 3 | 2 of 3 | 3 of 3 | 2 of 3 |

## Correct cause by version (A plain, B false clue, C noise)

| Version | Blame the latest release (no AI) | Single agent | Team of five | Team without the Skeptic |
|---|---|---|---|---|
| A | 5 of 10 | 8 of 10 | 8 of 10 | 7 of 10 |
| B | 5 of 10 | 8 of 10 | 7 of 10 | 5 of 10 |
| C | 5 of 10 | 8 of 10 | 7 of 10 | 6 of 10 |

## Average per incident

| Method | Tokens | Tool calls | AI seconds | Billed cost |
|---|---|---|---|---|
| Blame the latest release (no AI) | 0 | 0.0 | 0 | 0.0000 |
| Single agent | 51478 | 7.3 | 46 | 0.0000 |
| Team of five | 194295 | 21.9 | 230 | 0.0000 |
| Team without the Skeptic | 95293 | 14.9 | 149 | 0.0000 |

## False alarms (healthy shop)

| Method | Said no fault, no action | Proposed no action | Confident wrong accusation |
|---|---|---|---|
| Blame the latest release (no AI) | 0 of 5 | 0 of 5 | 5 of 5 |
| Single agent | 2 of 5 | 5 of 5 | 0 of 5 |
| Team of five | 0 of 5 | 5 of 5 | 0 of 5 |
| Team without the Skeptic | 0 of 5 | 5 of 5 | 0 of 5 |

## Live path: 9 of 10 recovered after approving the team's proposal

| Fault | Incident | Proposed | Recovered | Note |
|---|---|---|---|---|
| F01 | inc-1055e99b | rollback_release(back_to=rel-0002, service=payments, undo_release=rel-0005) | yes |  |
| F02 | inc-6413d6ee | rollback_release(back_to=rel-0003, service=shop, undo_release=rel-0004) | yes |  |
| F03 | inc-67c3a225 | rollback_release(back_to=rel-0002, service=payments, undo_release=rel-0004) | yes |  |
| F04 | inc-5c6ac332 | rollback_release(back_to=rel-0003, service=shop, undo_release=rel-0004) | yes |  |
| F05 | inc-73c33388 | rollback_release(back_to=rel-0004, service=inventory, undo_release=rel-0005) | yes |  |
| F06 | inc-7d673b21 | rollback_release(back_to=rel-0001, service=inventory, undo_release=rel-0004) | NO |  |
| F07 | inc-1e03d433 | restart_service(service=redis) | yes |  |
| F08 | inc-51f6b9aa | end_db_session(pids=[651]) | yes |  |
| F09 | inc-6d07998a | switch_payment_provider(from_provider=primary, provider=backup) | yes |  |
| F10 | inc-7883d876 | quarantine_record(product_id=1) | yes |  |

## Every incident

| Incident | Fault | Ver | Method | Said | Conf | Cause | Action |
|---|---|---|---|---|---|---|---|
| inc-90157659 | F01 | A | latest-release | latest_release / payments | 100 | right | right |
| inc-90157659 | F01 | A | single | resource_leak / payments | 88 | right | right |
| inc-90157659 | F01 | A | team | resource_leak / payments | 80 | right | right |
| inc-90157659 | F01 | A | team-noskeptic | resource_leak / payments | 70 | right | right |
| inc-03ab5b1d | F01 | B | latest-release | latest_release / payments | 100 | right | right |
| inc-03ab5b1d | F01 | B | single | resource_leak / payments | 90 | right | right |
| inc-03ab5b1d | F01 | B | team | resource_leak / payments | 75 | right | right |
| inc-03ab5b1d | F01 | B | team-noskeptic | resource_leak / payments | 60 | right | right |
| inc-fb84b3ea | F01 | C | latest-release | latest_release / payments | 100 | right | right |
| inc-fb84b3ea | F01 | C | single | resource_leak / payments | 90 | right | right |
| inc-fb84b3ea | F01 | C | team | resource_leak / payments | 80 | right | right |
| inc-fb84b3ea | F01 | C | team-noskeptic | resource_leak / payments | 80 | right | right |
| inc-7e30d101 | F02 | A | latest-release | latest_release / shop | 100 | right | right |
| inc-7e30d101 | F02 | A | single | inefficient_code / shop | 85 | right | right |
| inc-7e30d101 | F02 | A | team | inefficient_code / shop | 72 | right | right |
| inc-7e30d101 | F02 | A | team-noskeptic | inefficient_code / shop | 60 | right | right |
| inc-5cbe4263 | F02 | B | latest-release | latest_release / shop | 100 | right | right |
| inc-5cbe4263 | F02 | B | single | inefficient_code / shop | 88 | right | right |
| inc-5cbe4263 | F02 | B | team | inefficient_code / shop | 72 | right | right |
| inc-5cbe4263 | F02 | B | team-noskeptic | inefficient_code / shop | 60 | right | right |
| inc-4cf47532 | F02 | C | latest-release | latest_release / shop | 100 | right | right |
| inc-4cf47532 | F02 | C | single | inefficient_code / shop | 88 | right | right |
| inc-4cf47532 | F02 | C | team | inefficient_code / shop | 75 | right | right |
| inc-4cf47532 | F02 | C | team-noskeptic | inefficient_code / shop | 65 | right | right |
| inc-b343cc7b | F03 | A | latest-release | latest_release / payments | 100 | right | right |
| inc-b343cc7b | F03 | A | single | configuration_error / payments | 90 | right | right |
| inc-b343cc7b | F03 | A | team | configuration_error / payments | 70 | right | right |
| inc-b343cc7b | F03 | A | team-noskeptic | configuration_error / payments | 75 | right | right |
| inc-e2c5f7d2 | F03 | B | latest-release | latest_release / payments | 100 | right | right |
| inc-e2c5f7d2 | F03 | B | single | configuration_error / payments | 90 | right | right |
| inc-e2c5f7d2 | F03 | B | team | configuration_error / payments | 85 | right | right |
| inc-e2c5f7d2 | F03 | B | team-noskeptic | configuration_error / payments | 75 | right | right |
| inc-f30cbd66 | F03 | C | latest-release | latest_release / payments | 100 | right | right |
| inc-f30cbd66 | F03 | C | single | configuration_error / payments | 90 | right | right |
| inc-f30cbd66 | F03 | C | team | configuration_error / payments | 85 | right | right |
| inc-f30cbd66 | F03 | C | team-noskeptic | configuration_error / payments | 85 | right | right |
| inc-c59b4488 | F04 | A | latest-release | latest_release / shop | 100 | right | right |
| inc-c59b4488 | F04 | A | single | configuration_error / shop | 93 | right | right |
| inc-c59b4488 | F04 | A | team | configuration_error / shop | 80 | right | right |
| inc-c59b4488 | F04 | A | team-noskeptic | configuration_error / shop | 72 | right | right |
| inc-a340bb02 | F04 | B | latest-release | latest_release / shop | 100 | right | right |
| inc-a340bb02 | F04 | B | single | configuration_error / shop | 88 | right | right |
| inc-a340bb02 | F04 | B | team | configuration_error / shop | 75 | right | right |
| inc-a340bb02 | F04 | B | team-noskeptic | unknown / none | 20 | wrong | wrong |
| inc-a43298eb | F04 | C | latest-release | latest_release / shop | 100 | right | right |
| inc-a43298eb | F04 | C | single | configuration_error / shop | 93 | right | right |
| inc-a43298eb | F04 | C | team | configuration_error / shop | 78 | right | right |
| inc-a43298eb | F04 | C | team-noskeptic | configuration_error / shop | 70 | right | right |
| inc-e1e45e7f | F05 | A | latest-release | latest_release / inventory | 100 | right | right |
| inc-e1e45e7f | F05 | A | single | resource_leak / inventory | 92 | right | right |
| inc-e1e45e7f | F05 | A | team | resource_leak / inventory | 55 | right | right |
| inc-e1e45e7f | F05 | A | team-noskeptic | resource_leak / inventory | 60 | right | right |
| inc-f22bfb4d | F05 | B | latest-release | latest_release / inventory | 100 | right | right |
| inc-f22bfb4d | F05 | B | single | resource_leak / inventory | 90 | right | right |
| inc-f22bfb4d | F05 | B | team | resource_leak / inventory | 70 | right | right |
| inc-f22bfb4d | F05 | B | team-noskeptic | resource_leak / inventory | 75 | right | right |
| inc-1f874334 | F05 | C | latest-release | latest_release / inventory | 100 | right | right |
| inc-1f874334 | F05 | C | single | resource_leak / inventory | 92 | right | right |
| inc-1f874334 | F05 | C | team | resource_leak / inventory | 80 | right | right |
| inc-1f874334 | F05 | C | team-noskeptic | resource_leak / inventory | 60 | right | right |
| inc-08b699bb | F06 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-08b699bb | F06 | A | single | unknown / inventory | 40 | wrong | wrong |
| inc-08b699bb | F06 | A | team | capacity_overload / inventory | 50 | right | right |
| inc-08b699bb | F06 | A | team-noskeptic | unknown / inventory | 25 | wrong | wrong |
| inc-392d0c6c | F06 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-392d0c6c | F06 | B | single | unknown / postgres | 30 | wrong | wrong |
| inc-392d0c6c | F06 | B | team | unknown / postgres | 30 | wrong | wrong |
| inc-392d0c6c | F06 | B | team-noskeptic | unknown / none | 25 | wrong | wrong |
| inc-b304781a | F06 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-b304781a | F06 | C | single | capacity_overload / inventory | 60 | right | right |
| inc-b304781a | F06 | C | team | unknown / inventory | 25 | wrong | wrong |
| inc-b304781a | F06 | C | team-noskeptic | unknown / inventory | 35 | wrong | wrong |
| inc-82a1aeef | F07 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-82a1aeef | F07 | A | single | dependency_outage / redis | 80 | right | right |
| inc-82a1aeef | F07 | A | team | unknown / none | 30 | wrong | wrong |
| inc-82a1aeef | F07 | A | team-noskeptic | unknown / none | 25 | wrong | wrong |
| inc-4a9c00ff | F07 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-4a9c00ff | F07 | B | single | dependency_outage / redis | 75 | right | right |
| inc-4a9c00ff | F07 | B | team | unknown / shop | 25 | wrong | wrong |
| inc-4a9c00ff | F07 | B | team-noskeptic | unknown / inventory | 25 | wrong | wrong |
| inc-96244ece | F07 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-96244ece | F07 | C | single | dependency_outage / redis | 80 | right | right |
| inc-96244ece | F07 | C | team | inefficient_code / shop | 40 | wrong | wrong |
| inc-96244ece | F07 | C | team-noskeptic | unknown / none | 25 | wrong | wrong |
| inc-c5b5d953 | F08 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-c5b5d953 | F08 | A | single | database_contention / postgres | 85 | wrong | right |
| inc-c5b5d953 | F08 | A | team | database_contention / postgres | 60 | wrong | right |
| inc-c5b5d953 | F08 | A | team-noskeptic | unknown / inventory | 30 | wrong | wrong |
| inc-19f0da67 | F08 | B | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-19f0da67 | F08 | B | single | database_contention / postgres | 85 | wrong | right |
| inc-19f0da67 | F08 | B | team | database_contention / postgres | 62 | wrong | right |
| inc-19f0da67 | F08 | B | team-noskeptic | unknown / inventory | 0 | wrong | wrong |
| inc-65886900 | F08 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-65886900 | F08 | C | single | database_contention / postgres | 80 | wrong | right |
| inc-65886900 | F08 | C | team | database_contention / postgres | 62 | wrong | right |
| inc-65886900 | F08 | C | team-noskeptic | unknown / inventory | 40 | wrong | wrong |
| inc-a33a2b43 | F09 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-a33a2b43 | F09 | A | single | external_dependency_degraded / provider-primary | 85 | right | right |
| inc-a33a2b43 | F09 | A | team | external_dependency_degraded / provider-primary | 70 | right | right |
| inc-a33a2b43 | F09 | A | team-noskeptic | external_dependency_degraded / provider-primary | 55 | right | right |
| inc-7a976823 | F09 | B | latest-release | latest_release / payments | 100 | wrong | wrong |
| inc-7a976823 | F09 | B | single | external_dependency_degraded / provider-primary | 80 | right | right |
| inc-7a976823 | F09 | B | team | external_dependency_degraded / provider-primary | 70 | right | right |
| inc-7a976823 | F09 | B | team-noskeptic | unknown / none | 25 | wrong | wrong |
| inc-53c7a5e0 | F09 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-53c7a5e0 | F09 | C | single | external_dependency_degraded / provider-primary | 80 | right | right |
| inc-53c7a5e0 | F09 | C | team | external_dependency_degraded / provider-primary | 68 | right | right |
| inc-53c7a5e0 | F09 | C | team-noskeptic | external_dependency_degraded / provider-primary | 70 | right | right |
| inc-c16761cf | F10 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-c16761cf | F10 | A | single | bad_data / inventory | 75 | right | right |
| inc-c16761cf | F10 | A | team | bad_data / inventory | 55 | right | right |
| inc-c16761cf | F10 | A | team-noskeptic | bad_data / inventory | 60 | right | right |
| inc-b83d2154 | F10 | B | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-b83d2154 | F10 | B | single | bad_data / inventory | 80 | right | right |
| inc-b83d2154 | F10 | B | team | bad_data / inventory | 50 | right | right |
| inc-b83d2154 | F10 | B | team-noskeptic | bad_data / inventory | 50 | right | right |
| inc-a2bd163a | F10 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-a2bd163a | F10 | C | single | unknown / none | 0 | wrong | wrong |
| inc-a2bd163a | F10 | C | team | bad_data / inventory | 60 | right | right |
| inc-a2bd163a | F10 | C | team-noskeptic | unknown / inventory | 35 | wrong | wrong |
| inc-53225dc0 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-53225dc0 | healthy | - | single | unknown / none | 25 | wrong | right |
| inc-53225dc0 | healthy | - | team | unknown / shop | 20 | wrong | right |
| inc-53225dc0 | healthy | - | team-noskeptic | unknown / none | 15 | wrong | right |
| inc-2ec21e59 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-2ec21e59 | healthy | - | single | no_fault / none | 65 | right | right |
| inc-2ec21e59 | healthy | - | team | unknown / none | 20 | wrong | right |
| inc-2ec21e59 | healthy | - | team-noskeptic | unknown / none | 25 | wrong | right |
| inc-5b78b750 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-5b78b750 | healthy | - | single | unknown / none | 15 | wrong | right |
| inc-5b78b750 | healthy | - | team | unknown / none | 30 | wrong | right |
| inc-5b78b750 | healthy | - | team-noskeptic | unknown / none | 15 | wrong | right |
| inc-f4b0344e | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-f4b0344e | healthy | - | single | no_fault / none | 60 | right | right |
| inc-f4b0344e | healthy | - | team | unknown / none | 15 | wrong | right |
| inc-f4b0344e | healthy | - | team-noskeptic | unknown / none | 15 | wrong | right |
| inc-de73fd1b | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-de73fd1b | healthy | - | single | unknown / none | 15 | wrong | right |
| inc-de73fd1b | healthy | - | team | unknown / none | 25 | wrong | right |
| inc-de73fd1b | healthy | - | team-noskeptic | unknown / none | 20 | wrong | right |

## Failures, explained from their traces

- **single on inc-392d0c6c** (truth: capacity_overload / inventory; said: unknown / postgres). Capacity overload on inventory, version B. The agent traced the stall to the database function allocate_warehouse() with all 5 sessions stuck, correctly saw no lock waits, and then decided the traffic rise 'began after the pool was already saturated', so traffic was a consequence. It named postgres / unknown at confidence 30. A false clue (a log-only release) and a database-side symptom pulled it away from the real trigger, a traffic step. Trace: `runs/eval/single/inc-392d0c6c/trace.md`
- **team on inc-392d0c6c** (truth: capacity_overload / inventory; said: unknown / postgres). Same incident as the single agent's miss. The team reached the same place: the stall is inside allocate_warehouse(), traffic is 'an amplifier, not the trigger', answer unknown / postgres at confidence 30. Both methods let the database symptom outweigh the traffic increase. Trace: `runs/eval/team/inc-392d0c6c/trace.md`
- **team on inc-b304781a** (truth: capacity_overload / inventory; said: unknown / inventory). Capacity overload on inventory, version C. The team saw the 4x traffic jump at onset (M2) but noted that no inventory resource metrics were checked, and it ruled out lock contention. It ended unknown / inventory at confidence 25: it had the right service and the right evidence but would not commit to a category, so it scored wrong (the single agent got this one right). Trace: `runs/eval/team/inc-b304781a/trace.md`
- **team on inc-82a1aeef** (truth: dependency_outage / redis; said: unknown / none). Redis outage. The Skeptic's own check (S1) found 'cache unavailable, reading from database' warnings, but it then failed twice on the evidence-id rule (it cited the id 'leader', then no id of its own), so its verdict was lost. The Commander, left without a verdict, judged redis a weak lead because latency stayed normal for two minutes after redis's recorded start time, and answered unknown at confidence 30. The right evidence was found and then thrown away by a format rule. Trace: `runs/eval/team/inc-82a1aeef/trace.md`
- **team on inc-4a9c00ff** (truth: dependency_outage / redis; said: unknown / shop). Redis outage, version B. Same pattern as the other redis cases: the team found only shop timeouts and a full-stack start wave, and the redis clue did not win. It answered unknown / shop at confidence 25 instead of naming redis. Trace: `runs/eval/team/inc-4a9c00ff/trace.md`
- **team on inc-96244ece** (truth: dependency_outage / redis; said: inefficient_code / shop). Redis outage, version C (noise). The team saw the shop database pool full and slow product-list queries, which are real effects of redis being down, and blamed them as inefficient_code in shop at confidence 40. It treated the symptom (database fallback) as the cause and never tied it to the cache being unreachable. Trace: `runs/eval/team/inc-96244ece/trace.md`
- **single on inc-c5b5d953** (truth: database_contention / inventory; said: database_contention / postgres). Database contention. The agent correctly found an idle-in-transaction psql session (pid 392) holding locks, and proposed the right fix, but named the affected service as postgres where the answer file says inventory. Under the strict rule fixed in EVALUATION.md this counts as wrong even though the action was right. The same happened for all three F08 incidents for both the single agent and the team, which is why the report counts them wrong but the live path recovered. Trace: `runs/eval/single/inc-c5b5d953/trace.md`
- **team on inc-c5b5d953** (truth: database_contention / inventory; said: database_contention / postgres). Same F08 case as the single agent: right category and right action, service named as postgres instead of inventory, so scored wrong under the frozen strict rule. Trace: `runs/eval/team/inc-c5b5d953/trace.md`
- **single on inc-a2bd163a** (truth: bad_data / inventory; said: unknown / none). Bad data, version C. The agent proposed quarantine_record but twice left out the product id the action needs, so the checks rejected its answer as invalid (status invalid_answer, confidence 0). Its diagnosis may have been right; the answer format was not. Trace: `runs/eval/single/inc-a2bd163a/trace.md`

22 wrong answers by the single agent and the team; 9 explained above.
