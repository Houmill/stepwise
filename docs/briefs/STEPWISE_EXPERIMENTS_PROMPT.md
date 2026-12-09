Stepwise: behaviour and agent experiments (complete brief)

Reader: Claude Code, working in the Stepwise repository with the author. This replaces any earlier version of this file.

Purpose. Find out, with small honest experiments, (1) which fine-grained behaviour signals carry real information about how a person works through written arithmetic, and (2) whether an agent that can read those signals and test its own hypotheses does better than one that cannot. Nothing here is allowed to change a diagnosis until the evidence justifies it.

Fixed date. Hackathon submission deadline: Saturday 12 December 2026, 03:00 CET. This work is time-boxed around it (section 11).

0. How to work through this
Read the build brief, CLAUDE.md, docs/RELATE_NOTES.md and docs/IMPROVEMENT_LOG.md first.
Follow the order in section 11. One /goal per stage (section 12), each proven by output shown in the session.
Items marked ASK FIRST need the author's decision. Present options and a recommendation, then wait.
Commit after each stage with a message naming the experiment.
1. Ground rules

The 12 design rules in the build brief, the improvement-loop protocol and "never weaken a test or evaluation" all still apply. In addition:

Behaviour never changes a mastery status during these experiments. Signals are recorded and analysed only. Adoption is a separate later decision (section 9).
Probe, do not conclude. An uncertain signal may be used to choose what to test next. It may never be used to judge a person. A wasted problem is cheap; a wrong label is not.
Hypotheses and analysis are written down before data is collected (section 6). Results that show nothing are reported as plainly as those that show something.
Behavioural wording only. "Paused over five seconds before 7 of 9 regrouping steps" is allowed. Words about character, motivation or emotion are not, in code output, prompts, reports or model responses.
Adults only. No data from children.
Language-model spending is controlled (section 7). No full-split model runs.
Existing results must not move. Experiment 4 proves this and runs in CI.
2. Research background (for the README; verify before citing)
Idea    Research it rests on    Strength
Step-level errors reveal specific faulty procedures    Brown & Burton (1978), BUGGY; Brown & VanLehn (1980), Repair Theory    Strong; already the basis of Stepwise
Very fast responses indicate guessing and should be discounted    Wise & Kong (2005), response time effort    Strong, though time thresholds misclassify some responses
Trial-and-error against feedback goes with poor learning    Baker, Corbett, Koedinger & Wagner (2004), "gaming the system"    Strong
More drilling does not fix a missing prerequisite    Beck & Gong (2013), wheel-spinning    Strong
Slow but correct basic facts indicate counting, not retrieval    Siegler & Shrager (1984); Ashcraft and others on the problem-size effect    Strong
Time spent, in general    Goldhammer et al. (2014): the link between time and correctness reverses between routine and problem-solving tasks    Ambiguous by design
Slowing down after an error    Rabbitt (1966); Danielmeier & Ullsperger (2011)    Established in simple reaction-time tasks; unknown for multi-step arithmetic
Digits typed and deleted before committing    No established finding known to the author    Exploratory

Confirm each reference yourself before it goes in the README. Cite nothing you have not confirmed.

3. Capture specification (extends the shared event format)

New event types in the browser tool. All are optional: the importer must still accept sessions without them, and the synthetic generator need not produce them.

Event    Fields    Notes
session_start    session_id, student, at, input (keyboard or touch), viewport, feedback    One per session
focus / blur    attempt_id, step_index, t    A box gains or loses focus
key    attempt_id, step_index, kind (digit or delete), value (digit only), t    Every keystroke inside a box, before commit
entry    existing fields, plus t    The committed value (meaning unchanged)
feedback_shown    attempt_id, step_index or null for the whole problem, correct, t    When right or wrong is displayed
visibility    state (hidden or visible), t    Tab switched away or back
attempt_end    existing fields, plus t    

Rules:

t is monotonic milliseconds from performance.now(), relative to session_start. Keep the existing wall-clock at fields.
Capture only events inside the practice tool. No mouse paths, camera, audio, free text or network identifiers.
Bump the event format version. Keep the importer backward compatible, with fixtures for old and new formats.

Derived per-entry measures (deterministic, computed on import, stored as properties on Entry):

Property    Definition
latency_first_key_ms    Focus on the box to the first keystroke
typing_ms    First keystroke to commit
edits_before_commit    Number of delete keystrokes before commit
changed_before_commit    Committed value differs from the first value typed
away_ms    Time the tab was hidden during this step; excluded from the latencies
after_feedback    right, wrong or none: the most recent feedback seen before this entry
z_latency    latency_first_key_ms standardised within the same person and step kind

Keep the raw keystroke stream as a compact log on Attempt, not as nodes. Do not add behaviour-pattern nodes yet (section 9).

4. The experiments
Experiment 0: instrumentation (no participants)

Goal: know the measurements are trustworthy before interpreting them.

Scripted browser runs (Playwright) with known delays; compare captured t values with the script. Report timing error on keyboard and on emulated touch.
Count events per problem for each procedure, and the store size with the new properties.
Confirm tab-away time is excluded from latencies.
Output: a table in docs/EXPERIMENTS.md and a decision on anything too noisy to use.
Experiment 1: author self-pilot

Goal: check the pipeline end to end on real input.

The author completes the session protocol (section 5) once.
Run the analysis on that one session. Nothing is concluded from one person; this only finds bugs.
ASK FIRST whether this session may be committed as stores/student_captured.rl, labelled as the author's own.
Experiment 2: small adult pilot

Goal: see which signals carry information in real behaviour.

6 to 10 adult volunteers recruited by the author.
Each completes the session protocol in section 5 (about 25 minutes).
Hypotheses H0 to H5 and the analysis are fixed in section 6.
Experiment 3: think-aloud

Goal: check that a signal means what we think it means.

2 or 3 of the volunteers do a second short session of about 8 problems, speaking their thoughts aloud. The author takes notes by hand. No audio recording.
Afterwards each long pause and each pre-commit edit is matched to one of: retrieving a fact, calculating, checking earlier work, unsure, distracted, other.
Output: a small table of how often each signal meant what.
Experiment 4: robustness on synthetic data

Goal: prove the new signals cannot corrupt existing results.

Inject random pauses, edits and tab-aways into synthetic sessions.
Assert that every mastery status and diagnosis on the dev split is unchanged and the evaluation table is identical. This assertion runs in CI.
Experiment 5: the agent's hypothesis loop

Goal: an agent that suspects, tests and remembers, with every step auditable in the graph; and a test of whether behaviour makes its suspicions better.

5a. The loop (product code)

New read-only tool get_behaviour_summary(skill): the derived measures from section 3, aggregated per sub-skill, in behavioural wording.
New proposal propose_probe(skill, basis, procedure, constraints): the sub-skill the agent suspects, the entry ids it rests on, and the problem that would test it. The validator checks that the skill exists, the cited entries exist, and the constraints are in the procedure's closed list.
Deterministic code writes a Hypothesis node: (Hypothesis)-[:ABOUT]->(Skill), (Hypothesis)-[:RESTS_ON]->(Entry), (Hypothesis)-[:TESTED_BY]->(Attempt).
The outcome is set by a fixed rule after the probe attempt, never by the model: confirmed (first-entry accuracy on the target skill in the probe at or below the struggling threshold, or a matching error type seen), refuted (every opportunity right), otherwise inconclusive.
New named query hypothesis_audit: every hypothesis, what it rested on, how it was tested, how it turned out.
No mastery status changes because a hypothesis was written or resolved. A test asserts this.

5b. Does behaviour help the agent? (offline, on pilot data)

For each pilot participant, give the agent only the first half of the session. Ask it to name up to three sub-skills it expects errors on in the second half, citing evidence.
Run twice with the identical prompt and model: once with get_behaviour_summary, once with accuracy-based tools only.
Score both against what actually happened in the second half (H6, section 6).

What 5b cannot show. Synthetic students have no real behaviour, so on synthetic data this experiment only checks that the loop runs and the validator holds. Any statement that behaviour helps the agent comes from the pilot participants alone and is exploratory.

Experiment 6: a small recorded agent sample

Goal: see the language-model agents work on real cases and have a recording for the demo, without paying for a full split.

Not the full dev split. Exactly these runs, each for both the graph agent and the baseline agent, same prompt and model, differing only in tools:
dev-18 (single gap) first, alone. This is the demo recording.
Then a sample of six: dev-18, dev-28 (the student the rule policy lost), one two-gap student, one careless no-gap student (dev-06 or dev-17), one clean student, one thin-data student (dev-09). Where no alias is given, take the first student of that archetype in alias order and record which.
Every decision is appended to data/recorded/ so --recorded replays with no key and no network. Replayed output is labelled as recorded.
Report in prose, per student: what each agent chose, where the graph agent differed from the rule policy, validator rejections and fallbacks. No row in the results table and no medians: six students is an illustration, not a measurement. Say so, and say the full run was skipped to limit cost.
One recorded run of the hypothesis loop (5a) on the author's own captured session, also labelled as an illustration.
5. Session protocol for participants
Consent (section 8) shown and agreed in the tool before anything is recorded.
A pseudonymous alias is assigned (for example p03). No list linking aliases to names is kept.
Device and input method are recorded automatically.
Warm-up: 3 problems, discarded from analysis.
Main block: 24 problems: 8 subtraction (several needing regrouping, some across zeros), 8 multiplication (3 digits by 2 digits), 8 long division (4-digit dividend), hard enough that adults make some errors. The same problems in the same order for everyone, from a fixed seed, arranged so both halves of the session contain every sub-skill.
Feedback condition: 12 problems with feedback at the end of the problem, 12 with feedback after every step. Half the participants get end-feedback first, half step-feedback first.
Three closing questions (multiple choice, optional): how often they do written arithmetic; whether they used paper or a calculator alongside (they are asked not to); whether anything interrupted them.
The participant downloads the session file and hands it to the author, or deletes it. Nothing uploads automatically.
6. Hypotheses and analysis plan

Write this section into docs/EXPERIMENTS.md and commit it before any file exists under data/pilot/.

All comparisons are within person (using z_latency or within-person differences), so fast and slow people and different devices are not mixed. Entries with tab-away time or the idle flag are excluded. Warm-up problems are excluded.

#    Hypothesis    Measure    Role
H0    Multiply steps take longer for larger tables (6 to 9) than smaller (2 to 5)    Difference in latency_first_key_ms    Positive control. A well-known effect. If it does not appear, timing capture is too noisy and no other timing result is interpreted.
H1    First entries that turn out wrong (given prior) follow longer hesitation than right ones, for the same step kind    z_latency, wrong versus right; AUC for predicting wrong from z_latency    Main
H2    Steps with edits before commit are more often wrong than steps without    Error rate by edits_before_commit > 0    Main
H3    In step-feedback mode, the entry after "wrong" feedback is slower than the entry after "right" feedback    z_latency by after_feedback    Exploratory
H4    Rapid successive entries on one step (three or more within a short window, fixed in advance) occur in step-feedback mode and end on a correct value more often than first entries do    Count and outcome of such runs    Exploratory
H5    A sub-skill where a person is correct but slow in the first half has a higher error rate in the second half than one where they are correct and fast    Second-half error rate by first-half group    Exploratory
H6    An agent that can read behaviour predicts a person's second-half error skills better than the same agent without it    Share of named sub-skills with at least one second-half error, with versus without the behaviour tool, per participant    Exploratory (Experiment 5b)

Analysis rules:

For each hypothesis report the effect size, a bootstrap confidence interval over participants, and how many participants show the predicted direction ("7 of 9").
No extra thresholds, subgroups or exclusions beyond those written here. Anything added later is labelled "post hoc".
With 6 to 10 people everything is exploratory. Say so in every summary.
Build and test the whole pipeline on synthetic sessions with planted effects and on the author's self-pilot before opening the volunteers' data.

Code: eval/behaviour.py, reading from Relate stores built by the importer, run as python -m eval.behaviour --stores <dir>, writing eval/behaviour_results.md.

7. Language-model runs: key, model and cost control
ASK FIRST before the first live call. The author supplies ANTHROPIC_API_KEY in the shell environment. Never write the key to a file, a log, a recording or a commit. If a key is ever committed, stop and tell the author to revoke it.
Models. Read the model from ANTHROPIC_MODEL. Develop and debug on claude-haiku-5-5. Record the runs that will be shown on claude-sonnet-5-5 unless the author chooses otherwise. If Haiku makes the same choices as Sonnet on the sample, report that.
Measure before spending. Each API response reports its token usage. Accumulate it and print, after every student: input tokens, output tokens, and cost. Keep prices in one config file with the date they were read, and tell the author to check them against the current pricing page (at the time of writing, per million tokens: Sonnet 5.5 $2 input and $10 output; Haiku 5.5 $0.10 and $0.50 for prompts up to 100,000 tokens; Opus 5.5 $4 and $20).
Stop points. After the first student (dev-18) print the real cost and an extrapolation for the remaining runs, then stop for the author's approval. Stop again if cumulative spending passes the limit the author sets (suggest 30 US dollars); do not continue without approval.
Reduce tokens. Use prompt caching for the system prompt and tool definitions. Keep tool results compact. Cap the number of model turns per decision and fall back deterministically when the cap is hit; record that it happened.
No full-split model runs for any experiment in this brief. The rule-based policies continue to cover the full table.
Recording. All live decisions are saved so every later run, test and demo uses --recorded.
8. Consent and data handling

Shown in the tool before the session starts, requiring an explicit "I agree":

This is a small study of how people work through written arithmetic. The tool records what you type in each box, what you delete or change, when you see right or wrong feedback, when you leave the tab, and the timing of each of these. It records nothing outside this page. You take part under a code name; your real name is not stored. Your data stays on this device until you choose to hand over the file. You can stop at any time, and you can ask for your file to be deleted afterwards. Results will be reported only as totals across participants.

Handling:

Adults only. Volunteers are told the purpose and may decline without giving a reason.
Raw pilot sessions live in data/pilot/, which is git-ignored and never committed. A test asserts no file there is tracked. The public repository contains only aggregate results.
Pilot data sent to the language model in Experiment 5b contains aliases and step data only. Tell the author before the first such call, since it leaves the device.
The exception to non-publication is the author's own session, if the author chooses.
Typing rhythm is behavioural data about a person. Treat it as personal data: collect only what section 3 lists, keep it only as long as the analysis needs, delete on request. The author is responsible for checking any data-protection obligations that apply. This brief is not legal advice.
Nothing here is described anywhere as data about students or children.
9. Adoption rule (after the experiments)

A signal may be proposed for use in the product only if all of these hold:

The positive control H0 appeared.
The signal's effect is in the predicted direction for a clear majority of participants, with a confidence interval that excludes zero.
The think-aloud notes do not contradict the interpretation.

Even then, ASK FIRST. The two candidate uses:

Discount rapid guesses: a correct entry reached by rapid cycling does not count as an opportunity.
Fragile mastery: a skill that is mastered by accuracy but consistently slow against the person's own baseline is reported with a note, without changing its status.

Each would go through the normal improvement loop with a rules_version bump, measured on dev. Only then do behaviour patterns become a closed list of nodes linked from entries, in behavioural wording.

A signal that fails the rule stays as a recorded property and is reported as "captured, not used". The agent may still use recorded signals to choose probes (rule 2 in section 1).

10. Tests
Importer accepts old and new event formats; old sessions produce graphs identical to before.
Derived measures: hand-built event sequences with known answers for each property in section 3, including tab-away exclusion.
Experiment 4's unchanged-results assertion, in CI.
eval/behaviour.py recovers planted effects from synthetic sessions and reports no effect when none is planted.
No file under data/pilot/ is tracked by git.
Validator: rejects a probe citing a missing entry, an unknown skill, or constraints outside the closed list.
Hypothesis outcomes are set only by the fixed rule; writing or resolving a hypothesis changes no mastery status.
get_behaviour_summary output contains only words from an allowed behavioural vocabulary (a test scans for trait words).
Recorded replay: with no API key set and network disabled, the recorded runs reproduce exactly.
Cost accounting: token totals printed equal the sum of the usage reported in the recorded responses.
11. Order of work and cuts

Order:

Capture (section 3)
Experiment 0
Experiment 4
Analysis pipeline on synthetic data, hypotheses committed
Experiment 1 (author session)
Experiment 5a (hypothesis loop)
Experiment 6 (recorded agent sample), with the cost stop after the first student
Experiments 2 and 3 as volunteers are available
Experiment 5b on their data
Write-up (section 13)

This work must not delay the submission essentials: the demo gives the same result on the judging dates, the quick start works on a stock Mac, the repository is public with the relate topic, the video is recorded.

If time is short, cut in this order: Experiment 3, H5, H4, Experiment 5b, the six-student sample (keep the dev-18 recording), Experiment 2 reduced to 4 participants. Never cut Experiment 0 or Experiment 4, because they protect existing results.

If the pilot cannot be run before the deadline, ship the capture, Experiments 0 and 4, the tested analysis pipeline, the hypothesis loop and its recorded illustration, and describe the pilot in the README as planned work with its hypotheses already fixed.

12. /goal conditions

Capture and instrumentation

/goal The browser tool emits the event types in section 3 of STEPWISE_EXPERIMENTS_PROMPT.md, the importer stores the derived per-entry measures, and `pytest -q` and `npm test` exit 0 including old-format compatibility, derived-measure fixtures and the tab-away exclusion. docs/EXPERIMENTS.md contains the Experiment 0 table of timing error on keyboard and emulated touch, events per problem and store size, produced by a scripted run shown in this session.

Safety of existing results

/goal With random pauses, edits and tab-aways injected into the dev sessions, `python -m eval.run --split dev` prints a table identical to eval/results.md, and a test asserting unchanged mastery statuses and diagnoses passes in CI, shown in this session.

Analysis pipeline, before real data

/goal docs/EXPERIMENTS.md contains hypotheses H0 to H6 and the analysis rules exactly as in section 6, committed before any file exists under data/pilot/ (shown by git log and a directory listing). `python -m eval.behaviour` recovers planted effects from synthetic sessions and reports no effect when none is planted, with both outputs shown, and `pytest -q` exits 0.

Hypothesis loop

/goal `pytest -q` exits 0 including tests that the validator rejects a probe citing a missing entry or an unknown skill, that hypothesis outcomes are set only by the fixed rule, that no mastery status changes when a hypothesis is written, and that behaviour summaries contain no trait words. `python -m stepwise query hypothesis_audit --store <copy>` prints at least one hypothesis with its evidence, probe attempt and outcome, shown in this session.

Recorded agent sample

/goal After a live run on dev-18 the session shows input tokens, output tokens, cost and an extrapolation for the remaining runs, followed by the author's approval in this session before any further live call. data/recorded/ then holds decisions for the students listed in Experiment 6 for both agents, the replay with no API key set reproduces them exactly (shown), cumulative cost is printed, and docs/EXPERIMENTS.md describes per student what each agent chose, labelled as an illustration.

Pilot analysis (after the author supplies session files)

/goal `python -m eval.behaviour --stores <pilot stores>` has written eval/behaviour_results.md with, for each of H0 to H6, the effect size, a bootstrap confidence interval and the number of participants showing the predicted direction, plus the sample size and a statement that the results are exploratory. `git ls-files data/pilot` prints nothing.
13. Write-up

In docs/EXPERIMENTS.md and a short README section:

what was captured and why, with the verified references from section 2;
the hypotheses as fixed in advance;
the result for each, including those that showed nothing;
what the think-aloud notes said the signals meant;
the hypothesis loop: one audited example from suspicion to outcome;
the recorded agent sample in prose, with what it cost, labelled as an illustration;
which signals are used, which are captured but not used, and why;
the limits: adults not children, a handful of people, one tool, one sitting, a six-student agent sample.
