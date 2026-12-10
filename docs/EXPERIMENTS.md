# Behaviour and agent experiments

Brief: [STEPWISE_EXPERIMENTS_PROMPT.md](briefs/STEPWISE_EXPERIMENTS_PROMPT.md). Behaviour is **recorded and analysed
only**: no mastery rule, diagnosis or policy reads it (tested in `tests/test_behaviour.py`). Participants are adults;
nothing here is data about students or children.

## Summary (status on 25 November 2026)

**No person has taken part yet.** In this repository: the capture, the robustness check (Experiment 4), the
hypothesis loop (5a) and the recorded agent sample (Experiment 6). An adult pilot with hypotheses fixed in advance
is future work. Its tooling (a study mode in the browser, an analysis pipeline tested on synthetic participants, and
a scripted timing check of the capture, all within 10 ms) was built and then removed to keep the repository to the
hackathon scope; it is in git history at commit `79e735f`.

Every result below therefore comes from simulated students.

### What is captured, and why

For every box, the tool records when it was focused, each digit typed or deleted before the entry is committed,
the feedback shown, and when the tab was hidden. Each entry gets the measures in [Capture](#capture-event-format-2).
Each measure is there because published work suggests what it might mean. Whether it means that here is what the
pilot is for:

| Signal | Why it might carry information | How strong the support is |
|---|---|---|
| Wrong step values and their error types (already the basis of Stepwise) | Step-level errors reveal specific faulty procedures (Brown & Burton, 1978; Brown & VanLehn, 1980) | Strong |
| Very short latency before the first key | Answers given too fast to have read the item indicate low effort (Wise & Kong, 2005) | Strong in low-stakes tests; time thresholds misclassify some answers |
| Rapid runs of entries against step feedback (H4) | Trial and error against a tutor's feedback goes with poorer learning (Baker, Corbett, Koedinger & Wagner, 2004) | Strong, in tutor classrooms |
| Long latency on correct multiplication facts (H0, H5) | Larger problems take longer, and slow correct answers suggest a computing strategy instead of retrieval (Ashcraft, 1992; Siegler & Shrager, 1984) | Strong for basic facts; H0 is the positive control |
| Latency before wrong entries (H1) | The link between time on task and success depends on task difficulty and skill, and reverses between reading and problem solving (Goldhammer et al., 2014) | Ambiguous by design |
| Latency after wrong feedback (H3) | People slow down after an error (Rabbitt, 1966; Danielmeier & Ullsperger, 2011) | Established in simple choice-reaction tasks; unknown for multi-step arithmetic |
| Digits typed and deleted before committing (H2) | No established finding is known to the author | Exploratory |

Wheel-spinning, where students who do not master a skill early rarely master it with more of the same practice
(Beck & Gong, 2013), is the reason the policies probe prerequisites instead of repeating a failed problem. No
captured signal stands for it.

References. Each was checked on 2026-11-25 against a publisher record, a citation index or the author's
publication list. Only abstracts and catalogue records were read, not the full texts:
- Ashcraft, M. H. (1992). Cognitive arithmetic: A review of data and theory. *Cognition*, 44(1–2), 75–106.
- Baker, R. S., Corbett, A. T., Koedinger, K. R., & Wagner, A. Z. (2004). Off-task behavior in the Cognitive Tutor
  classroom: When students "game the system". *Proceedings of ACM CHI 2004*, 383–390.
- Beck, J. E., & Gong, Y. (2013). Wheel-spinning: Students who fail to master a skill. *AIED 2013*, LNCS 7926,
  431–440.
- Brown, J. S., & Burton, R. R. (1978). Diagnostic models for procedural bugs in basic mathematical skills.
  *Cognitive Science*, 2(2). doi:10.1207/s15516709cog0202_4
- Brown, J. S., & VanLehn, K. (1980). Repair theory: A generative theory of bugs in procedural skills. *Cognitive
  Science*, 4(4), 379–426. doi:10.1207/s15516709cog0404_3
- Danielmeier, C., & Ullsperger, M. (2011). Post-error adjustments. *Frontiers in Psychology*, 2, 233.
  doi:10.3389/fpsyg.2011.00233
- Goldhammer, F., Naumann, J., Stelter, A., Tóth, K., Rölke, H., & Klieme, E. (2014). The time on task effect in
  reading and problem solving is moderated by task difficulty and skill. *Journal of Educational Psychology*,
  106(3), 608–626.
- Rabbitt, P. M. A. (1966). Errors and error correction in choice-response tasks. *Journal of Experimental
  Psychology*, 71, 264–272.
- Siegler, R. S., & Shrager, J. (1984). Strategy choices in addition and subtraction: How do children know what to
  do? In C. Sophian (Ed.), *The origins of cognitive skills* (pp. 229–293). Erlbaum.
- Wise, S. L., & Kong, X. (2005). Response time effort: A new measure of examinee motivation in computer-based
  tests. *Applied Measurement in Education*, 18, 163–183.

### The hypotheses, fixed in advance

H0 to H6 and the analysis rules are in [Hypotheses and analysis plan](#hypotheses-and-analysis-plan-fixed-before-any-pilot-data).
They were committed in `7898f54` (2026-11-25, 15:20 CET), with operational definitions. No file has existed
under `data/pilot/`, which is git-ignored.

### Results

None: H0 to H6 need pilot data. The analysis pipeline, when it existed, recovered planted effects from synthetic
participants and reported none when none was planted; that tested the code, not people. It also showed that at 4 to
8 participants the bootstrap intervals are too narrow, so a real result would be reported as "k of n participants".

### The hypothesis loop: one example from suspicion to outcome

The example is from simulated dev-18, whose true gap is subtraction with regrouping (`sub_regroup`). It uses the
deterministic loop policy, with no language model. Reproduce it with
`python -m eval.hypothesis_loop --alias dev-18 --budget 6 --store loop.rl`, then
`python -m stepwise query hypothesis_audit --store loop.rl`.

1. In problem 2, a long division, dev-18 got a remainder step wrong: typed 1, expected 6, classified
   `E_REMAINDER`. The policy suspected `remainder` (hypothesis `h:dev-18:2`, resting on that one entry) and set a
   small long division as the probe (75 ÷ 7). The one remainder step in it was right, so the fixed rule set
   **refuted**.
2. Problem 2 also had a wrong subtraction step inside the division: typed 16, expected 4, `E_SUB_REGROUP`. The
   policy then suspected `sub_regroup` (`h:dev-18:3`) and set 586 − 187 as the probe. All 4 first entries on regrouping steps in it
   were wrong, and 4 entries showed an error type that points to `sub_regroup`, so the rule set **confirmed**.
3. Each hypothesis is a node linked to its skill (`ABOUT`), to the entries it rests on (`RESTS_ON`) and to the
   probe attempt (`TESTED_BY`). `hypothesis_audit` prints all three with the probe's counts. No Mastery node was
   written or changed by either hypothesis, and a test checks this.

The same six problems also show the rule's weak point. The first hypothesis, `place_value` (`h:dev-18:1`), was
**confirmed** although place value is not dev-18's gap: the probe had 2 of 3 place-value steps right and one
matching error. The clause "a matching error type seen" confirms on a single slip. On the dev students this
clause alone gave 4 of the 5 confirmations on the two careless students with no gap under rules r6 (8 of 11 under r5; [table](#experiment-5a-the-hypothesis-loop)).
A confirmation means "the suspected error happened again", not "the skill is a gap".

### The recorded agent sample

The graph agent and the final-answers agent each worked 24 problems for six simulated dev students, on Sonnet 5.5
and on Haiku 5.5. Each agent was recorded per student, with the rule-based graph policy alongside for comparison.
It cost about $4.10 in all: Sonnet $3.79, Haiku $0.23, and a discarded first Haiku run $0.06. The recordings replay
with no key and no network, matching the live runs line for line until 10 December 2026. That day's engine fixes
(multiplication carries, fraction simplifying) change what Haiku's graph agent sees for dev-28 on 4 of its decisions,
and rules r6 (a cause is named only when its all-time accuracy agrees) change what the agents see on a few more:
replayed under r6, `eval.sample` reports divergences for Sonnet on dev-08 (1), dev-06 (1) and dev-05 (2), and for
Haiku on dev-28 (4), dev-06 (6) and dev-09 (5). The choices are the recorded ones. Everything below was recorded
under r5; replayed under r6 two endings change: Haiku's graph agent on dev-06 ends with no diagnosis, and the
rule-based policy on dev-28 ends naming nothing instead of quotient_estimate.

What happened, on Sonnet:
- The graph agent found the gap on dev-28, which the rules never found.
- It did worse than the rules on dev-08 and dev-09.
- All agents and the rules correctly named nothing for the careless student and the clean student.

On Haiku, the graph agent ended on a false diagnosis for the careless student (under r5; under r6 the all-time
check holds it back). Six students are an illustration,
not a measurement. Details per student are in [The recorded sample](#the-recorded-sample-2026-11-25).

### Which signals are used

**None.** Every signal is captured and stored, and none is read by a mastery rule, a diagnosis or a policy.
`tests/test_behaviour.py` checks this, and Experiment 4 shows that injected pauses, edits and tab-aways change no
status, diagnosis or table line. The adoption rule (section 9 of the brief) needs the positive control H0 to
appear and a signal's effect to hold for a clear majority of participants. With no participants, no signal can
meet it, so all are "captured, not used".

A language-model agent of kind `hypothesis`, which would have read a behaviour summary to choose what to probe,
was planned and dropped with the pilot.

### Limits

- **No people yet.** If the pilot runs, it will have adults, not children, and a handful of them: 6 to 10
  volunteers, using one tool, in one sitting each. With so few, every result will be exploratory, and the
  bootstrap intervals are known to be too narrow at that size.
- **Capture timing was checked only in an automated browser on one Mac** (emulated touch and hidden tab). Real
  phones and on-screen keyboards were not tested.
- **Every student in the agent sample and the hypothesis loop is simulated.** The agent sample is six students,
  an illustration and not a measurement. The full dev split was not run with the language-model agents, to limit
  cost.
- **CI is started by hand.** Since 25 November the CI workflow runs only when started by hand, to save Actions
  minutes. The Experiment 4 assertion and every other test run with `pytest -q` before each push.

## Capture (event format 2)

The browser tool writes, besides its entries, `session_start` (format, session id, pseudonym, input method,
viewport, feedback mode), `focus` and `blur` of a box, `key` (a digit typed or a delete, per box, before the entry
is committed), `feedback_shown` (right or wrong displayed, for one step or the whole problem) and `visibility` (tab
hidden or shown). Each carries `t`, monotonic milliseconds since that page's session started (`performance.now()`);
entries and attempt ends carry it too, next to the wall-clock `at`. Nothing outside the tool is captured.
Code: `web/src/capture.ts`; format and measures: `src/stepwise/graph/behaviour.py`.

On import, each entry of a format 2 session gets these properties (format 1 sessions get none, and their graph is
unchanged):

| property | definition |
|---|---|
| `t` | session time of the commit |
| `latency_first_key_ms` | last focus on the box before the first key of this entry, to that key, less hidden-tab time |
| `typing_ms` | first key to commit, less hidden-tab time |
| `edits_before_commit` | delete keys after the first digit typed for this entry (deletes that clear an earlier committed value are a replacement, already in the graph) |
| `changed_before_commit` | the box content before the first such edit differs from the committed value (cursor assumed at the end) |
| `away_ms` | hidden-tab time from that focus to the commit |
| `after_feedback` | `right`, `wrong` or `none`: the latest feedback of this attempt shown before the commit |
| `z_latency` | `latency_first_key_ms` standardised within the same person and step kind, over entries with no hidden time and no idle flag (at least 3; else none) |

The raw stream stays on the Attempt as `behaviour_log`, compact JSON `[t, code, step, value]`; there are no
behaviour nodes. The teacher store receives none of it.

## Experiment 4: robustness on synthetic data

`eval/inject_behaviour.py` adds format 2 events to every dev session without touching an existing field: a focus
and keys before every entry (random think time, 10% long pauses of 10–90 s), edits before the commit on 15% of
entries, hidden-tab spells of 2 s to 2 minutes on 8%, and feedback events. `python -m eval.run --split dev
--inject-behaviour 7` then prints the diagnosis table and compares the whole dev diagnosis section with
eval/results.md:

```
Diagnosis on split 'dev' with injected behaviour (seed 7, 30 students, 12.4s)
| overall | 30 | 94% (17/18) | 94% (17/18) | 22% (2/9) | 67% (2/3) | 100% (18/18) | 100% (18/18) | 78% (7/9) | 0% (0/3) | 0% (0/18) | 100% (9/9) | 0% (0/3) | 8.2% (126/1538) |
Identical to the diagnosis-dev section of eval/results.md: yes
```

`tests/test_robustness.py` (in CI) checks that the injection keeps every existing field and really adds behaviour
(dev-18: a latency on every entry, more than 5 hidden-tab entries, 20 with edits, 10 long pauses), and that over
all 30 dev students every Mastery version (skill, sequence, status, time, accuracy, opportunities, current), every
diagnosis and baseline output and the dev table are identical with and without it. A deliberate leak (an edit
before commit marking the entry wrong) makes it fail.


## Hypotheses and analysis plan (fixed before any pilot data)

Section 6 of the brief, unchanged (its table set as markdown):

Write this section into docs/EXPERIMENTS.md and commit it before any file exists under data/pilot/.

All comparisons are within person (using z_latency or within-person differences), so fast and slow people and different devices are not mixed. Entries with tab-away time or the idle flag are excluded. Warm-up problems are excluded.

| # | Hypothesis | Measure | Role |
|---|---|---|---|
| H0 | Multiply steps take longer for larger tables (6 to 9) than smaller (2 to 5) | Difference in latency_first_key_ms | Positive control. A well-known effect. If it does not appear, timing capture is too noisy and no other timing result is interpreted. |
| H1 | First entries that turn out wrong (given prior) follow longer hesitation than right ones, for the same step kind | z_latency, wrong versus right; AUC for predicting wrong from z_latency | Main |
| H2 | Steps with edits before commit are more often wrong than steps without | Error rate by edits_before_commit > 0 | Main |
| H3 | In step-feedback mode, the entry after "wrong" feedback is slower than the entry after "right" feedback | z_latency by after_feedback | Exploratory |
| H4 | Rapid successive entries on one step (three or more within a short window, fixed in advance) occur in step-feedback mode and end on a correct value more often than first entries do | Count and outcome of such runs | Exploratory |
| H5 | A sub-skill where a person is correct but slow in the first half has a higher error rate in the second half than one where they are correct and fast | Second-half error rate by first-half group | Exploratory |
| H6 | An agent that can read behaviour predicts a person's second-half error skills better than the same agent without it | Share of named sub-skills with at least one second-half error, with versus without the behaviour tool, per participant | Exploratory (Experiment 5b) |

Analysis rules:

For each hypothesis report the effect size, a bootstrap confidence interval over participants, and how many participants show the predicted direction ("7 of 9").
No extra thresholds, subgroups or exclusions beyond those written here. Anything added later is labelled "post hoc".
With 6 to 10 people everything is exploratory. Say so in every summary.
Build and test the whole pipeline on synthetic sessions with planted effects and on the author's self-pilot before opening the volunteers' data.

The pipeline that implemented these rules was removed with the rest of the pilot tooling (see the summary).

## Experiment 5a: the hypothesis loop

A probe (`propose_probe`) names the sub-skill an agent suspects, the entry ids the suspicion rests on, and a
problem to test it. `validate_probe` (src/stepwise/agent/validator.py) rejects an unknown skill, a cited entry
that does not exist or belongs to another student, an empty basis, and constraints outside the procedure's closed
list. It then applies every check of an ordinary proposal. After the student works the probe, deterministic code
(src/stepwise/agent/hypotheses.py) writes `(Hypothesis)-[:ABOUT]->(Skill)`, `-[:RESTS_ON]->(Entry)` and
`-[:TESTED_BY]->(Attempt)`, and sets the outcome by the brief's fixed rule:

- **confirmed:** first-entry accuracy on the skill in the probe is 0.60 or below, or an entry in the probe shows
  an error type that points to the skill;
- **refuted:** every first entry on the skill is right;
- **inconclusive:** anything else, including a probe with no step on the skill.

Nothing in the loop reads or writes Mastery. A test (`tests/test_hypotheses.py`) compares every Mastery node
before and after a hypothesis is written and resolved. A second test runs the same student with the graph policy
and with the loop, and checks that the statuses are identical. `get_behaviour_summary(skill)` reports the section 3
measures in a closed behavioural vocabulary, leaving out entries with time away from the tab or the idle flag. A
test scans its output for trait words. Language-model variants of the loop were planned for 5b and dropped with the
pilot (10 December 2026); their unused tool definitions were removed.

**Shown on a store copy** (deterministic `HypothesisRulesPolicy`: the graph policy's choices, made into a probe
whenever the recent first entries on its target include wrong ones; no model):

    python -m eval.hypothesis_loop --alias dev-18 --budget 6 --store loop.rl
    dev-18 (gaps: sub_regroup): 6 problems, 5 probes; confirmed 4, refuted 1, inconclusive 0
    python -m stepwise query hypothesis_audit --store loop.rl
    {"hypothesis": "h:dev-18:3", "skill": "sub_regroup",
     "rests_on": [{"entry": "dev-18-hypothesis-rules-a002:e12", "value": "16", "expected": "4",
                   "error": "E_SUB_REGROUP"}],
     "probe_attempt": "dev-18-hypothesis-rules-a004", "outcome": "confirmed",
     "probe_opportunities": 4, "probe_right": 0, "probe_matching_errors": 4, ...}

**What the fixed rule does on dev students** (24 problems, this policy, rules r6; under r5 dev-28 had 11 probes and
6 confirmations, dev-06 14 and 7, dev-17 13 and 4):

| Student | Gaps | Probes | Confirmed | On a true gap | Confirmed by the error clause alone |
|---|---|---|---|---|---|
| dev-18 | sub_regroup | 23 | 21 | 20 | 4 |
| dev-28 | mult_facts_high | 10 | 3 | 1 | 3 |
| dev-06 | none (careless) | 13 | 5 | 0 | 4 |
| dev-17 | none (careless) | 12 | 0 | 0 | 0 |

The clause "a matching error type seen" confirms a hypothesis on a single slip. On the two careless students with
no gap, it produced 4 of the 5 confirmations (8 of 11 under r5). This is a property of the rule as fixed in the brief, and it is
reported rather than tuned: a confirmation means "the suspected error happened again in the probe", not "the skill
is a gap". The loop records suspicions. Diagnosis remains the mastery rules' job. These four students are an
illustration on simulated data, not a measurement.

## Experiment 6: recorded agent sample

`python -m eval.sample` runs the graph agent and the final-answers agent on the six dev students of the brief:
- dev-18;
- dev-28;
- dev-08, the first two-gap student in alias order;
- dev-06, careless;
- dev-05, the first clean student in alias order;
- dev-09, thin data.

Both agents get the same prompt and model and run 24 problems each, with the rule-based graph policy run
alongside for comparison. Every decision, with the usage of every API response, goes to
`data/recorded/sample/<model>/llm-<kind>/<alias>.jsonl`. `--recorded` replays it with no key and no network.

Prices are in `src/stepwise/agent/prices.json`, with the date they were read; check them against the current pricing
page. The system prompt and tools are cached (explicit marker), and so is the growing conversation of a decision
(automatic marker). Tool results are compact JSON. A decision that reaches the turn cap (8), or a refusal, falls back
deterministically and is recorded as such.

The runner has these rails:
- It refuses to overwrite a recording.
- Until dev-18 is recorded, only dev-18 may run live.
- It stops before a student once the recorded spending reaches `--limit` (default 30 US dollars).
- Printed totals are recomputed from the recordings and checked against the responses.
- A recording that contains the API key is deleted, and the run stops.

`tests/test_sample.py` exercises all of this with a fake client.

### The recorded sample (2026-11-25)

**This is an illustration, not a measurement.** It covers six simulated dev students, with no table row and no
medians. The full dev split was not run with the language-model agents, to limit cost. Each agent worked 24
problems per student. The first is fixed, so 23 are chosen. "Stable from problem n" means the diagnosis's top
skill was a true gap for three problems in a row from problem n. Replay:
`python -m eval.sample --recorded --model claude-sonnet-5-5 --compare claude-haiku-5-5`. It needs no key and no
network, and its output matches the live runs, apart from the divergences noted above (engine fixes and r6).

**Cost.**
- Sonnet 5.5, all six students: 701 requests, 139,040 output tokens, 921,904 cache-write and 940,202 cache-read
  input tokens, $3.79. Cache writes are the largest part.
- Haiku 5.5, the same six: 633 requests, $0.23.
- A discarded first Haiku run of dev-18: $0.06. It was run with the bug below.
- About $4.10 in all. The spending limit was $30.

**A harness bug found by the first live run.** The final-answers agent's proposal tool had an optional
`target_skill` field. That agent never sees skill ids, so Haiku wrote free text into the field, and the validator
rejected 67 of its proposals as an unknown skill. The field was removed for that agent only, and the run was
recorded again.

**Per student, Sonnet 5.5.** In what follows, "graph" is the graph agent, "final answers" is the final-answers
agent, and "rules" is the rule-based graph policy run alongside.

- **dev-18** (gap: sub_regroup). Graph targeted sub_regroup on all 23 problems and was stable from problem 3.
  Final answers went from long division to subtraction and addition and was stable from problem 6. Rules probed
  place_value and remainder first and was stable from problem 4.
  - Graph agreed with rules on 21 of 23 problems.
  - Rejections: graph 1, final answers 2. Fallbacks: none.
- **dev-28** (gap: mult_facts_high; the student the rule policy loses). Graph tried mult_facts_low, then
  sub_regroup five times, then mostly mult_facts_high, and was stable from problem 11. Final answers settled on
  multiplication late and was stable from problem 22. Rules spread its probes over many sub-skills, chased
  sub_regroup and ended on quotient_estimate, so it never found the gap.
  - Graph agreed with rules on 2 of 23 problems.
  - Rejections: graph 3, all "no new problem satisfies the constraints". Final answers: none.
- **dev-08** (gaps: place_value, zero_in_quotient). Graph alternated between sub_regroup and place_value. It
  targeted place_value on 11 problems, but the problems it chose gave only 5 place_value opportunities, so the
  status stayed unknown and the diagnosis named nothing at the end. Final answers was stable on place_value from
  problem 10. Rules targeted place_value 23 times and was stable from problem 3. This is the clearest case of an
  agent's free choice doing worse than the rules.
  - Rejections: graph 11, all "no new problem satisfies the constraints". Final answers: 3.
- **dev-06** (careless, no gap). Graph spread its probes over multiplication facts and subtraction. Final answers
  gave subtraction on 22 of 23 problems. Rules probed the sub-skills with least evidence. All three ended with no
  diagnosis, which is the right answer here.
  - Graph agreed with rules on 0 of 23 problems.
  - Rejections: none.
- **dev-05** (clean). Graph spread its probes across multiplication and addition sub-skills. Final answers gave
  subtraction 23 times. Rules probed the sub-skills with least evidence. All three ended with no diagnosis, which
  is right.
  - Rejections: graph 1, final answers 16 (15 of them "no new problem satisfies the constraints": it kept asking
    for problems it had already been given).
- **dev-09** (thin data; gap: zero_in_quotient). Graph spent 20 problems on addition carrying and never came near
  zero_in_quotient. Final answers gave subtraction 23 times. Neither named the gap. Rules ended with
  zero_in_quotient on top, though not for three problems in a row.
  - Rejections: graph 3, final answers 11.

Fallbacks: no proposal anywhere reached the turn cap or a refusal, and no session fell back to the default
problem after repeated rejections.

**Haiku against Sonnet.** These are the problems, out of 23, on which the two models' agents made the same
choice:

| Student | Graph agent | Final-answers agent |
|---|---|---|
| dev-18 | 21 | 16 |
| dev-28 | 16 | 12 |
| dev-08 | 11 | 10 |
| dev-06 | 3 | 22 |
| dev-05 | 2 | 1 |
| dev-09 | 1 | 4 |

They agree where there is one clear gap, and diverge where there is no gap or little data. Haiku reached a stable
right diagnosis on dev-28 sooner (problem 7) and on dev-08 at all (problem 20). On careless dev-06, however, its
graph agent probed mult_facts_low 16 times in a row, and the diagnosis ended on mult_facts_low, which is false.
Neither model is shown to be better: six students cannot separate the two.
