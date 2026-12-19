# Interview questions

Fifteen hard questions about this project, with short answers based on the code and on the saved results.
Practise answering them aloud without reading. **Do not edit the numbers by hand**: this file is written by
`python run.py interview` from `docs/interview.template.md` and `lab/results/`, and a test fails if it is out of date.

"Strict" is the main score: the right category and the single right service. "Second" also accepts the
answers explained in question 8. Round 2 is the final round; round 1 is reported too.

## 1. Why use several agents instead of one?

The idea was to split the work: a Logs, a Metrics and a Code agent each have their own read-only tools and work at
the same time, a Commander plans and decides, and a Skeptic tries to disprove the leading cause. I treated that as
a hypothesis to test, not a fact. Result: in round 2 the team got {{r2_team}} of {{r2_n}} and the single agent
{{r2_single}} of {{r2_n}} on the strict score, with {{r2_ratio}} times the tokens. In round 1 it was {{r1_team}}
against {{r1_single}}. So on this test several agents did not help, and I say so in the first line of the README.

## 2. What did the Skeptic add?

I measured it by running the team without the Skeptic on the same incidents (it reuses the team's saved answers up to
the point where the Skeptic starts). Strict score, with and without the Skeptic: {{r1_team}} against
{{r1_noskeptic}} in round 1 and {{r2_team}} against {{r2_noskeptic}} in round 2. Without it the Commander often gave
up: {{r2_noskeptic_unknown}} of {{r2_n}} answers were "unknown" in round 2. So the Skeptic makes the team more
willing to commit to a tested answer. But the single agent, which has no Skeptic, scores as well as the team, so the
honest summary is: it repairs what the team structure costs, it does not beat one agent. The replay shows a case where
the Skeptic rejected the first leader and the answer changed.

## 3. How did you prevent leaks and cheating?

In layers. The agents only see a recorded snapshot through a few read-only tools. The hidden answers live in files
that are git-ignored and are opened by the scorer only after every investigation is finished (a test checks that the
report refuses to read them early). The release messages, diffs, logs and container names are searched for giveaway
words and fault ids (`lab/leaks.py`, with tests), and nothing outside `lab/` may name a fault. The model call is
sealed: `claude -p` runs with no built-in tools, no MCP servers, no memory, hooks or skills, from an empty temporary
folder outside the project, with the API key removed, and every call is checked and refused if the setup is not
sealed. A cheating test plants an answer file and checks that the model cannot read it. I could not prove the
absence of every leak, only that these tests pass.

## 4. Why is 30 incidents a small sample?

For the team in round 2 the 95% interval for {{r2_team}} of {{r2_n}} is {{r2_team_interval}}, about {{r2_team_width}}
points wide. A difference of two incidents ({{r1_team}} against {{r1_single}} in round 1) is inside that noise. Each
fault type has only {{tests_per_cell}} incidents per round, so the by-fault table says almost nothing about any one
fault. Every method ran once per incident, so I have no estimate of run-to-run variation, and the {{fault_types}} fault types
are ones I wrote myself. Pooled over both rounds it is {{pooled_team}} against {{pooled_single}} of {{pooled_n}} for
team and single: still a tie.

## 5. What would break at a larger scale?

Cost and limits first: the team uses {{r2_ratio}} times the tokens of one agent, my plan has a usage limit, and the
runner has its own daily request cap and a per-minute cap, so round 2 stopped and resumed many times. Next, the
data path: snapshots are read from one laptop's logs, Prometheus and database; a real system has far more
metrics and logs than eight read-only tools and clipped results can show. The audit log is one file with a hash
chain and no multi-writer locking. The gate is built for one shop and one open incident. Prompt and tool design were
tuned on {{fault_types}} synthetic fault types. At scale I would need sampling of telemetry, per-tenant permissions,
a queue, and a much larger and more varied test set.

## 6. Why two rounds, and what changed between them?

Round 1 ran under the tag `eval-v1`. The team was not better. I then fixed things I could justify (a budget that was
too small: the team hit the {{r1_limit}}-call limit in {{r1_team_limit_hits}} of {{r1_incidents}} round 1 runs; how a
rejected Skeptic verdict is handled; removing prompt rules that hinted at specific faults) and wrote them in
`EVALUATION.md` before testing. Reusing the same 30 incidents after seeing their results would be tuning on the test,
so round 2 uses 30 new incidents of the same {{fault_types}} types, was frozen under `eval-v2`, and is final. I report both.

## 7. How do you prove nothing changed after the freeze?

The tag `eval-v2` marks the commit. The runner refuses to start or resume unless `git diff` between the tag and the
working tree is empty for the investigation, evaluation and recovery code and the fault plan, and the settings equal
`evaluation/frozen-v2.json`. It checks again on every resume. The first round 2 answers were written after the tag
time. Later commits only add results, documents and new code in other folders (the dashboard, the README and
interview writers); `git diff eval-v2` over the frozen paths is empty, and you can run it yourself.

## 8. Why a strict score and a second score?

The key names one service per incident. For database contention it names the service that suffers, while the lock is in
the database, so an agent that found the lock, named the session and proposed the right fix still scores wrong. The
second score also accepts the database for that case and the shop for a traffic spike. It was added after round 1 was
seen, so I keep the strict score as the main number and show both. Under the second score the single agent and the team
both gain {{r2_odd_single}} incidents in round 2. The key is a limitation of my design, not a result.

## 9. How does the approval gate keep actions safe?

The AI never writes a command. It names a cause; normal code turns that into a proposal from a fixed list of
{{actions}} actions, each with a stated risk and a way to reverse it. A person must approve that exact action with its
exact parameters. An approval works once and expires after {{approval_minutes}} minutes, a changed parameter needs a new
one, and targets that do not exist cannot be approved. Every proposal, approval, refusal and result goes into an
append-only log in which each line carries the fingerprint of the one before it, so edits are detected.

## 10. How do you decide the shop has recovered, and what did the live test show?

Only rules decide, never an AI: checkout success above {{success_percent}}% and p95 under {{p95_seconds}} seconds,
healthy without a break for {{hold_seconds}} seconds. In the live path of round 2, {{r2_live}} of {{r2_live_n}} incidents
returned to normal after approving the team's proposal ({{r1_live}} of {{r1_live_n}} in round 1). In the one miss the team used its whole tool budget and answered "unknown" with low confidence, so it proposed no
action and nothing could be run.

## 11. What if a log line contains instructions?

Text from logs, code comments and the database goes into the prompts inside data tags with a rule that it is information,
never an instruction. More important, the agents cannot act: they have read-only tools, and a real action needs a
person and comes from the fixed list. There is a test where an order hidden in a log line runs nothing, and the
incident page escapes everything it shows and runs no script. I did not build a large prompt-injection test set,
so I would not claim robustness beyond those cases.

## 12. How is the model call sealed, and what happens at the usage limit?

Each call is a fresh `claude -p` process in an empty temp folder with tools, MCP, settings, memory, skills and slash
commands all off, the key removed (so nothing is billed to an API account), and a fixed model that never falls back
to another. The reply reports its own setup; if it is not sealed the run stops. When the plan's usage limit or my
daily cap is reached, the run saves its state and stops. On resume, finished AI calls are read from a cache keyed by
the exact request, so nothing is repeated or counted twice, and an answer file is written only when a run is complete.

## 13. What happens on a false alarm?

Five healthy shops per round get an alert text. The no-AI rule accused the shop {{r2_latest_accused}} of {{r2_alarms}}
times. No AI method accused anything. In round 2 the single agent said "no fault" {{r2_single_nofault}} of
{{r2_alarms}} times, and the team {{r2_team_nofault}} times: it used its whole budget and answered "unknown" with no
action. That is safe but it is not a clean all-clear, which matters because on-call people need to trust "nothing is
wrong".

## 14. Why was the team not better? What do you actually know?

I know the facts: equal strict scores, {{r2_ratio}} times the cost, and the team sometimes ran out of its tool budget
or let a misleading clue win (the failures are explained from their traces in the reports). I do not know the cause. My
hypotheses are that the same small model reads the same evidence in every role, that four agents share one budget,
and that the Commander's judgement is the weak step. I have not tested these, and I would not present them as findings.

## 15. What is not covered, and what would you do next?

The faults are created in a small test shop on a laptop, not in production, with {{fault_types}} fault types I designed.
One model, one run per incident, 30 incidents per round, and a key with the limit described in question 8. Next: repeat
each incident several times to measure variance, add many more incidents and fault types, try other models, make the
key accept a set of services, test a cheaper team (fewer calls), and replay real incident data.
