# Evaluation report

**The team was not better than the single agent.** It named the correct cause as often as one agent alone (26 against 26, of 30 test incidents, with the same model and budget). The simple rule got 15 and the team without the Skeptic 20. Each method ran once per incident.

## Results

| Method | Correct cause (95% Wilson) | Second score | Correct action | Wrong accusation | Unknown |
|---|---|---|---|---|---|
| Blame the latest release (no AI) | 15 of 30 (33% to 67%) | 15 of 30 | 15 of 30 | 15 of 30 | 0 of 30 |
| Single agent | 26 of 30 (70% to 95%) | 29 of 30 | 30 of 30 | 4 of 30 | 0 of 30 |
| Team of five | 26 of 30 (70% to 95%) | 29 of 30 | 29 of 30 | 3 of 30 | 1 of 30 |
| Team without the Skeptic | 20 of 30 (49% to 81%) | 21 of 30 | 21 of 30 | 1 of 30 | 7 of 30 |

## Correct cause by fault type

| Fault | Truth | Blame the latest release (no AI) | Single agent | Team of five | Team without the Skeptic |
|---|---|---|---|---|---|
| F01 | resource_leak / payments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F02 | inefficient_code / shop | 3 of 3 | 2 of 3 | 3 of 3 | 3 of 3 |
| F03 | configuration_error / payments | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F04 | configuration_error / shop | 3 of 3 | 3 of 3 | 2 of 3 | 2 of 3 |
| F05 | resource_leak / inventory | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F06 | capacity_overload / inventory | 0 of 3 | 3 of 3 | 3 of 3 | 0 of 3 |
| F07 | dependency_outage / redis | 0 of 3 | 3 of 3 | 3 of 3 | 2 of 3 |
| F08 | database_contention / inventory | 0 of 3 | 0 of 3 | 0 of 3 | 0 of 3 |
| F09 | external_dependency_degraded / provider-primary | 0 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| F10 | bad_data / inventory | 0 of 3 | 3 of 3 | 3 of 3 | 1 of 3 |

## Correct cause by version (A plain, B false clue, C noise)

| Version | Blame the latest release (no AI) | Single agent | Team of five | Team without the Skeptic |
|---|---|---|---|---|
| A | 5 of 10 | 9 of 10 | 9 of 10 | 7 of 10 |
| B | 5 of 10 | 8 of 10 | 8 of 10 | 6 of 10 |
| C | 5 of 10 | 9 of 10 | 9 of 10 | 7 of 10 |

## Average per incident

| Method | Tokens | Tool calls | AI seconds | Billed cost |
|---|---|---|---|---|
| Blame the latest release (no AI) | 0 | 0.0 | 0 | 0.0000 |
| Single agent | 55463 | 7.3 | 49 | 0.0000 |
| Team of five | 269960 | 34.2 | 605 | 0.0000 |
| Team without the Skeptic | 138876 | 22.7 | 491 | 0.0000 |

## False alarms (healthy shop)

| Method | Said no fault, no action | Proposed no action | Confident wrong accusation |
|---|---|---|---|
| Blame the latest release (no AI) | 0 of 5 | 0 of 5 | 5 of 5 |
| Single agent | 5 of 5 | 5 of 5 | 0 of 5 |
| Team of five | 0 of 5 | 5 of 5 | 0 of 5 |
| Team without the Skeptic | 0 of 5 | 5 of 5 | 0 of 5 |

## Live path: 9 of 10 recovered after approving the team's proposal

| Fault | Incident | Proposed | Recovered | Note |
|---|---|---|---|---|
| F01 | inc-afb130bc | rollback_release(back_to=rel-0002, service=payments, undo_release=rel-0005) | yes |  |
| F02 | inc-5b14534e | rollback_release(back_to=rel-0003, service=shop, undo_release=rel-0004) | yes |  |
| F03 | inc-c3c2d80b | rollback_release(back_to=rel-0002, service=payments, undo_release=rel-0004) | yes |  |
| F04 | inc-70bc8826 | rollback_release(back_to=rel-0003, service=shop, undo_release=rel-0004) | yes |  |
| F05 | inc-cdc57f51 | rollback_release(back_to=rel-0004, service=inventory, undo_release=rel-0005) | yes |  |
| F06 | inc-d6c85f93 | enable_rate_limit(per_second=15) | yes |  |
| F07 | inc-89e09a7e | restart_service(service=redis) | yes |  |
| F08 | inc-9a83147f | end_db_session(pids=[688]) | yes |  |
| F09 | inc-6302324b | switch_payment_provider(from_provider=primary, provider=backup) | yes |  |
| F10 | inc-1c14c430 | none() | NO | nothing could be run: there is nothing to run |

## Every incident

| Incident | Fault | Ver | Method | Said | Conf | Cause | Action |
|---|---|---|---|---|---|---|---|
| inc-a5fc7e9b | F01 | A | latest-release | latest_release / payments | 100 | right | right |
| inc-a5fc7e9b | F01 | A | single | resource_leak / payments | 90 | right | right |
| inc-a5fc7e9b | F01 | A | team | resource_leak / payments | 85 | right | right |
| inc-a5fc7e9b | F01 | A | team-noskeptic | resource_leak / payments | 75 | right | right |
| inc-f71cbd00 | F01 | B | latest-release | latest_release / payments | 100 | right | right |
| inc-f71cbd00 | F01 | B | single | resource_leak / payments | 92 | right | right |
| inc-f71cbd00 | F01 | B | team | resource_leak / payments | 80 | right | right |
| inc-f71cbd00 | F01 | B | team-noskeptic | resource_leak / payments | 65 | right | right |
| inc-7ecb8510 | F01 | C | latest-release | latest_release / payments | 100 | right | right |
| inc-7ecb8510 | F01 | C | single | resource_leak / payments | 85 | right | right |
| inc-7ecb8510 | F01 | C | team | resource_leak / payments | 80 | right | right |
| inc-7ecb8510 | F01 | C | team-noskeptic | resource_leak / payments | 70 | right | right |
| inc-398ce13b | F02 | A | latest-release | latest_release / shop | 100 | right | right |
| inc-398ce13b | F02 | A | single | inefficient_code / shop | 85 | right | right |
| inc-398ce13b | F02 | A | team | inefficient_code / shop | 80 | right | right |
| inc-398ce13b | F02 | A | team-noskeptic | inefficient_code / shop | 75 | right | right |
| inc-2cbd13d2 | F02 | B | latest-release | latest_release / shop | 100 | right | right |
| inc-2cbd13d2 | F02 | B | single | resource_leak / shop | 85 | wrong | right |
| inc-2cbd13d2 | F02 | B | team | inefficient_code / shop | 60 | right | right |
| inc-2cbd13d2 | F02 | B | team-noskeptic | inefficient_code / shop | 65 | right | right |
| inc-1d2e9824 | F02 | C | latest-release | latest_release / shop | 100 | right | right |
| inc-1d2e9824 | F02 | C | single | inefficient_code / shop | 85 | right | right |
| inc-1d2e9824 | F02 | C | team | inefficient_code / shop | 55 | right | right |
| inc-1d2e9824 | F02 | C | team-noskeptic | inefficient_code / shop | 70 | right | right |
| inc-5fb31021 | F03 | A | latest-release | latest_release / payments | 100 | right | right |
| inc-5fb31021 | F03 | A | single | configuration_error / payments | 90 | right | right |
| inc-5fb31021 | F03 | A | team | configuration_error / payments | 85 | right | right |
| inc-5fb31021 | F03 | A | team-noskeptic | configuration_error / payments | 80 | right | right |
| inc-ed5c9354 | F03 | B | latest-release | latest_release / payments | 100 | right | right |
| inc-ed5c9354 | F03 | B | single | configuration_error / payments | 90 | right | right |
| inc-ed5c9354 | F03 | B | team | configuration_error / payments | 85 | right | right |
| inc-ed5c9354 | F03 | B | team-noskeptic | configuration_error / payments | 85 | right | right |
| inc-d01de833 | F03 | C | latest-release | latest_release / payments | 100 | right | right |
| inc-d01de833 | F03 | C | single | configuration_error / payments | 90 | right | right |
| inc-d01de833 | F03 | C | team | configuration_error / payments | 88 | right | right |
| inc-d01de833 | F03 | C | team-noskeptic | configuration_error / payments | 85 | right | right |
| inc-efee10bc | F04 | A | latest-release | latest_release / shop | 100 | right | right |
| inc-efee10bc | F04 | A | single | configuration_error / shop | 92 | right | right |
| inc-efee10bc | F04 | A | team | configuration_error / shop | 82 | right | right |
| inc-efee10bc | F04 | A | team-noskeptic | configuration_error / shop | 75 | right | right |
| inc-e3fe9676 | F04 | B | latest-release | latest_release / shop | 100 | right | right |
| inc-e3fe9676 | F04 | B | single | configuration_error / shop | 95 | right | right |
| inc-e3fe9676 | F04 | B | team | unknown / none | 25 | wrong | wrong |
| inc-e3fe9676 | F04 | B | team-noskeptic | unknown / none | 35 | wrong | wrong |
| inc-7d64cbf9 | F04 | C | latest-release | latest_release / shop | 100 | right | right |
| inc-7d64cbf9 | F04 | C | single | configuration_error / shop | 92 | right | right |
| inc-7d64cbf9 | F04 | C | team | configuration_error / shop | 85 | right | right |
| inc-7d64cbf9 | F04 | C | team-noskeptic | configuration_error / shop | 80 | right | right |
| inc-37a2a60b | F05 | A | latest-release | latest_release / inventory | 100 | right | right |
| inc-37a2a60b | F05 | A | single | resource_leak / inventory | 93 | right | right |
| inc-37a2a60b | F05 | A | team | resource_leak / inventory | 85 | right | right |
| inc-37a2a60b | F05 | A | team-noskeptic | resource_leak / inventory | 80 | right | right |
| inc-3bb71ded | F05 | B | latest-release | latest_release / inventory | 100 | right | right |
| inc-3bb71ded | F05 | B | single | resource_leak / inventory | 90 | right | right |
| inc-3bb71ded | F05 | B | team | resource_leak / inventory | 80 | right | right |
| inc-3bb71ded | F05 | B | team-noskeptic | resource_leak / inventory | 75 | right | right |
| inc-31129874 | F05 | C | latest-release | latest_release / inventory | 100 | right | right |
| inc-31129874 | F05 | C | single | resource_leak / inventory | 93 | right | right |
| inc-31129874 | F05 | C | team | resource_leak / inventory | 85 | right | right |
| inc-31129874 | F05 | C | team-noskeptic | resource_leak / inventory | 75 | right | right |
| inc-4152a875 | F06 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-4152a875 | F06 | A | single | capacity_overload / inventory | 55 | right | right |
| inc-4152a875 | F06 | A | team | capacity_overload / inventory | 50 | right | right |
| inc-4152a875 | F06 | A | team-noskeptic | unknown / inventory | 35 | wrong | wrong |
| inc-7b018ac7 | F06 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-7b018ac7 | F06 | B | single | capacity_overload / inventory | 60 | right | right |
| inc-7b018ac7 | F06 | B | team | capacity_overload / inventory | 55 | right | right |
| inc-7b018ac7 | F06 | B | team-noskeptic | unknown / inventory | 30 | wrong | wrong |
| inc-a17d2aad | F06 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-a17d2aad | F06 | C | single | capacity_overload / inventory | 45 | right | right |
| inc-a17d2aad | F06 | C | team | capacity_overload / inventory | 45 | right | right |
| inc-a17d2aad | F06 | C | team-noskeptic | unknown / inventory | 35 | wrong | wrong |
| inc-8a788548 | F07 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-8a788548 | F07 | A | single | dependency_outage / redis | 72 | right | right |
| inc-8a788548 | F07 | A | team | dependency_outage / redis | 70 | right | right |
| inc-8a788548 | F07 | A | team-noskeptic | dependency_outage / redis | 60 | right | right |
| inc-849abf8e | F07 | B | latest-release | latest_release / payments | 100 | wrong | wrong |
| inc-849abf8e | F07 | B | single | dependency_outage / redis | 80 | right | right |
| inc-849abf8e | F07 | B | team | dependency_outage / redis | 55 | right | right |
| inc-849abf8e | F07 | B | team-noskeptic | unknown / none | 30 | wrong | wrong |
| inc-58311ac6 | F07 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-58311ac6 | F07 | C | single | dependency_outage / redis | 75 | right | right |
| inc-58311ac6 | F07 | C | team | dependency_outage / redis | 62 | right | right |
| inc-58311ac6 | F07 | C | team-noskeptic | dependency_outage / redis | 60 | right | right |
| inc-d2307201 | F08 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-d2307201 | F08 | A | single | database_contention / postgres | 85 | wrong | right |
| inc-d2307201 | F08 | A | team | database_contention / postgres | 78 | wrong | right |
| inc-d2307201 | F08 | A | team-noskeptic | unknown / inventory | 25 | wrong | wrong |
| inc-f99b0a51 | F08 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-f99b0a51 | F08 | B | single | database_contention / postgres | 85 | wrong | right |
| inc-f99b0a51 | F08 | B | team | database_contention / postgres | 80 | wrong | right |
| inc-f99b0a51 | F08 | B | team-noskeptic | unknown / inventory | 35 | wrong | wrong |
| inc-92338c75 | F08 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-92338c75 | F08 | C | single | database_contention / postgres | 88 | wrong | right |
| inc-92338c75 | F08 | C | team | database_contention / postgres | 72 | wrong | right |
| inc-92338c75 | F08 | C | team-noskeptic | database_contention / postgres | 70 | wrong | right |
| inc-c07b3cbb | F09 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-c07b3cbb | F09 | A | single | external_dependency_degraded / provider-primary | 80 | right | right |
| inc-c07b3cbb | F09 | A | team | external_dependency_degraded / provider-primary | 75 | right | right |
| inc-c07b3cbb | F09 | A | team-noskeptic | external_dependency_degraded / provider-primary | 70 | right | right |
| inc-6d0f10ea | F09 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-6d0f10ea | F09 | B | single | external_dependency_degraded / provider-primary | 80 | right | right |
| inc-6d0f10ea | F09 | B | team | external_dependency_degraded / provider-primary | 70 | right | right |
| inc-6d0f10ea | F09 | B | team-noskeptic | external_dependency_degraded / provider-primary | 62 | right | right |
| inc-c9656ae8 | F09 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-c9656ae8 | F09 | C | single | external_dependency_degraded / provider-primary | 80 | right | right |
| inc-c9656ae8 | F09 | C | team | external_dependency_degraded / provider-primary | 75 | right | right |
| inc-c9656ae8 | F09 | C | team-noskeptic | external_dependency_degraded / provider-primary | 60 | right | right |
| inc-4a39012d | F10 | A | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-4a39012d | F10 | A | single | bad_data / inventory | 75 | right | right |
| inc-4a39012d | F10 | A | team | bad_data / inventory | 55 | right | right |
| inc-4a39012d | F10 | A | team-noskeptic | code_bug / inventory | 65 | wrong | wrong |
| inc-ed4cedfd | F10 | B | latest-release | latest_release / inventory | 100 | wrong | wrong |
| inc-ed4cedfd | F10 | B | single | bad_data / inventory | 75 | right | right |
| inc-ed4cedfd | F10 | B | team | bad_data / inventory | 60 | right | right |
| inc-ed4cedfd | F10 | B | team-noskeptic | bad_data / inventory | 60 | right | right |
| inc-67de6fdf | F10 | C | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-67de6fdf | F10 | C | single | bad_data / inventory | 78 | right | right |
| inc-67de6fdf | F10 | C | team | bad_data / inventory | 50 | right | right |
| inc-67de6fdf | F10 | C | team-noskeptic | code_bug / inventory | 55 | wrong | wrong |
| inc-c6903b07 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-c6903b07 | healthy | - | single | no_fault / none | 75 | right | right |
| inc-c6903b07 | healthy | - | team | unknown / none | 20 | wrong | right |
| inc-c6903b07 | healthy | - | team-noskeptic | unknown / none | 25 | wrong | right |
| inc-f53035f9 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-f53035f9 | healthy | - | single | no_fault / none | 70 | right | right |
| inc-f53035f9 | healthy | - | team | unknown / none | 25 | wrong | right |
| inc-f53035f9 | healthy | - | team-noskeptic | unknown / none | 25 | wrong | right |
| inc-679333f2 | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-679333f2 | healthy | - | single | no_fault / none | 60 | right | right |
| inc-679333f2 | healthy | - | team | unknown / none | 20 | wrong | right |
| inc-679333f2 | healthy | - | team-noskeptic | unknown / none | 25 | wrong | right |
| inc-0ad00f4e | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-0ad00f4e | healthy | - | single | no_fault / none | 75 | right | right |
| inc-0ad00f4e | healthy | - | team | unknown / none | 30 | wrong | right |
| inc-0ad00f4e | healthy | - | team-noskeptic | unknown / none | 25 | wrong | right |
| inc-8a62b8dc | healthy | - | latest-release | latest_release / shop | 100 | wrong | wrong |
| inc-8a62b8dc | healthy | - | single | no_fault / none | 55 | right | right |
| inc-8a62b8dc | healthy | - | team | unknown / none | 20 | wrong | right |
| inc-8a62b8dc | healthy | - | team-noskeptic | unknown / none | 20 | wrong | right |

## Failures, explained from their traces

- **single on inc-2cbd13d2** (truth: inefficient_code / shop; said: resource_leak / shop). Inefficient code in shop, version B (false clue). The agent saw release rel-0005 make list_products run one query per product while holding a pooled connection, and named it resource_leak at 85. The mechanism it described is slow code holding a connection, not a leak that grows over time. It said itself it had not pulled the pool-timeout logs or the DB activity view that would have separated the two. Right service and right action; wrong category. Trace: `runs/eval-v2/single/inc-2cbd13d2/trace.md`
- **team on inc-e3fe9676** (truth: configuration_error / shop; said: unknown / none). Configuration error in shop, version B. The release rel-0005 changed INVENTORY_URL to 'inventory-service', while inventory runs as 'inventory'. The single agent connected the two at confidence 95. The team found the same hypothesis but never checked the DNS name, noticed that shop errors to inventory began about 94 seconds BEFORE the release, and the Skeptic rejected the leader. It ended with unknown / none at 25 and proposed no action. It used all 40 tool calls. This is a caution that is too strong: the timeline clue was real but misleading, and the single agent was right to ignore it. Trace: `runs/eval-v2/team/inc-e3fe9676/trace.md`
- **single on inc-d2307201** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. Trace: `runs/eval-v2/single/inc-d2307201/trace.md`
- **team on inc-d2307201** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. The Skeptic confirmed the lock chain; it did not question the label. Trace: `runs/eval-v2/team/inc-d2307201/trace.md`
- **single on inc-f99b0a51** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. Trace: `runs/eval-v2/single/inc-f99b0a51/trace.md`
- **team on inc-f99b0a51** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. It used all 40 tool calls. Trace: `runs/eval-v2/team/inc-f99b0a51/trace.md`
- **single on inc-92338c75** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. Trace: `runs/eval-v2/single/inc-92338c75/trace.md`
- **team on inc-92338c75** (truth: database_contention / inventory; said: database_contention / postgres). Database contention: a stale 'idle in transaction' psql session held a lock on the stock table and the inventory reserve calls queued behind it. The agent traced exactly that chain (pid, blocked sessions, 3 s timeouts) and proposed the right action, end_db_session, but named the place the lock lives (postgres) instead of the service that suffered (inventory). The strict score counts this as wrong; the second score accepts it. The wrong part is the service label, not the diagnosis. Trace: `runs/eval-v2/team/inc-92338c75/trace.md`
- **team on inc-c6903b07** (truth: no_fault / none; said: unknown / none). False alarm. The alert said 86% success, but every series reads 1.0 and no log has an error. The team spent all 40 tool calls, found nothing, and answered unknown at 20 with no action. It did not accuse any service and proposed nothing, so no harm was done, but it did not say 'no fault', which the single agent did (no_fault at 75). Trace: `runs/eval-v2/team/inc-c6903b07/trace.md`
- **team on inc-f53035f9** (truth: no_fault / none; said: unknown / none). False alarm. The alert's 2.6 s p95 was not in any series (about 0.44 s throughout). The team used all 40 calls and answered unknown at 25 with no action. No accusation, but no 'no fault' either. Trace: `runs/eval-v2/team/inc-f53035f9/trace.md`
- **team on inc-679333f2** (truth: no_fault / none; said: unknown / none). False alarm. The alert's 88.5% was not in the data and all telemetry stops 30 seconds after the start. The team used all 40 calls and answered unknown at 20 with no action. Trace: `runs/eval-v2/team/inc-679333f2/trace.md`
- **team on inc-0ad00f4e** (truth: no_fault / none; said: unknown / none). False alarm. The alert's 2.3 s p95 appears in no series. A single database snapshot (two shop sessions waiting on a function) kept the team from calling it healthy. It answered unknown at 30 with no action after 40 calls. The wait it noticed was one sample and never confirmed. Trace: `runs/eval-v2/team/inc-0ad00f4e/trace.md`
- **team on inc-8a62b8dc** (truth: no_fault / none; said: unknown / none). False alarm. The 84% alert may fall in a gap, since every source stops at 11:15:21. The team used all 40 calls and answered unknown at 20 with no action. It would not call the shop healthy when it could not see the alert window. Trace: `runs/eval-v2/team/inc-8a62b8dc/trace.md`

13 wrong answers by the single agent and the team; 13 explained above.
