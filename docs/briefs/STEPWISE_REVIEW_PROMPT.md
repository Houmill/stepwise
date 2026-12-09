Stepwise: pre-submission review and fix brief

Reader: Claude Code, working in the Stepwise repository with the author. Purpose: an outside review of the project found two things that could break the judged demo, several places where the main claim is not yet proven by the numbers, and a list of cleanups and additions. This brief turns that review into ordered work.

The reviewer saw only a written description of the project, not the code. So Phase A is investigation: confirm or refute each suspicion before changing anything.

0. How to work through this
Read BUILD_BRIEF.md, CLAUDE.md, docs/RELATE_NOTES.md and docs/IMPROVEMENT_LOG.md first.
Do the phases in order: A (investigate), B (blockers), C (proof), D (cleanup), E (additions). Do not start a phase before the previous one is reviewed by the author.
One /goal per phase (section 9). Each condition must be shown by command output in the session.
Items marked ASK FIRST need the author's decision. Present the options and your recommendation, then wait.
Commit after each item with a message naming the item id (for example B1: staleness measured against store as-of).
1. Ground rules (unchanged, restated)
The 12 design rules in section 3 of BUILD_BRIEF.md still override everything here.
Never weaken a test or an evaluation to make it pass. If a check looks wrong, stop and ask.
Tune only on dev. The test and test2 splits are spent: do not run them for tuning, and do not quote their old numbers as current.
Ground truth stays out of every store. New evaluation code may read truth files; product code may not.
Every metric change follows the improvement-loop protocol: state the hypothesis, make one change, measure, log it in docs/IMPROVEMENT_LOG.md, keep it only if the target improves and nothing else clearly worsens.
Report counts as well as percentages everywhere ("2 of 9", not only "22%").
Honest wording wins over a better-looking number. If a result is unflattering, report it.
2. Phase A: investigate and report (no product code changes)

Write the answers to docs/REVIEW_FINDINGS.md, each with the command or code reference that proves it.

A1. Staleness clock. What does stale_days compare the newest opportunity against: the wall clock, the store's newest event, or the time of import? Run diagnose on a copy of stores/student_single_gap.rl with the clock simulated at 2026-12-16 (judging runs 12 to 16 December 2026; the committed evidence is dated early November 2026). Does the headline diagnosis survive, or does everything become unknown?

A2. Python version. What is the lowest Python version relate-db 1.2.0 supports? What exactly happens when a user on Python 3.9 runs the README quick start: at which command does it fail, and with what message?

A3. Baseline A. Does Baseline A always name a skill, even for a student with no weak skill? If so, its false-positive rate is high by construction, and the comparison does not isolate what the graph contributes.

A4. What the agent metric measures. In eval/agents.py, is the diagnosis computed by the same graph root_cause for every policy, with the policy only choosing problems? If so, "problems until the diagnosis is correct" mostly measures how fast any problem sequence produces evidence, not the value of the graph to the agent.

A5. Path depth. Over the dev split, what is the distribution of REQUIRES path lengths in returned root causes? How many are longer than one hop? Does the simulator make a gap in a deep skill cause failures in the skills above it, or is each skill's proficiency independent?

A6. Mastery version count. The class store holds 5,528 Mastery versions for 30 students. What share of new versions differ from their predecessor only in the evidence window, with the same status? Confirm whether this comes from the r5 rule that renews a judgement when newer practice arrives.

A7. Data licences. In data/curriculum/slice.jsonl, for each row type (standard, buildsTowards, learningComponent, lesson, misconception): which Learning Commons download did it come from, is that download labelled Open, and what licence and attribution does the row carry? Check ATTRIBUTION.md against the requirements in D6.

End Phase A with a short summary table: suspicion, confirmed or refuted, evidence, proposed action.

3. Phase B: blockers (could lose the whole evaluation)

B1. The demo must give the same result on any date. If A1 shows wall-clock staleness: make the reference time explicit and injectable.

Recommended default for diagnose, query, teacher-report and store building: staleness is measured against the store's newest event, and the output says "as of <that date>".
Add a --now option for callers who want wall-clock behaviour, and use it in the live practice loop.
Add a test that freezes time at 2026-12-16 and at 2027-06-01 and asserts the headline diagnosis on the committed store is unchanged.
ASK FIRST if you believe a different default is better; this changes what "stale" means.

B2. The quick start must work first time on a stock Mac.

If relate-db supports Python 3.9, add 3.9 to CI and lower the requirement only if the whole suite passes.
Otherwise: set requires-python so pip refuses clearly, lead the README quick start with the uv path, and keep the venv path as the alternative with the explicit interpreter (python3.11).
Add a CI job that runs the exact README quick-start block from a fresh clone on macOS, Linux and Windows. tests/test_docs.py should extract the commands from the README so the two cannot drift apart.
4. Phase C: prove the claim

The project's stated claim is that results are better because of the graph. The current tables do not isolate that. Add comparisons where the graph is the only difference. All new code goes in eval/; product code is not changed to make a comparison look better.

C1. Ablation: same rules, no prerequisite paths. A method that uses the identical mastery statuses but no REQUIRES traversal: candidate causes are all struggling sub-skills, ranked by first-entry accuracy. Report top-1, false positives and abstention next to the graph method. This shows what the path adds beyond the thresholds. If Baseline A always names a skill (A3), also add a thresholded version of it so the comparison is fair, and keep the original labelled as "always names a skill".

C2. Ablation: siloed evidence versus shared evidence. Compute mastery with evidence kept separate per procedure (a subtract step inside long division does not count toward sub_regroup evidence from the subtraction procedure, and the reverse). Over the same problem sequences, report: problems until the true gap skill leaves unknown, problems until the diagnosis is correct, and final correctness. This measures what the shared EXERCISES structure contributes, which is a real graph effect.

C3. A multi-hop example, and the procedure decision.

If A5 shows almost all paths are one hop, find or construct a legitimate case with a path of three or more hops (for example from fraction addition through equivalent fractions to multiplication facts) and make it the second worked example in the README and report.
If the simulator treats skills as independent, say so in the README limits; do not change the simulator to flatter the result.
ASK FIRST: for each of the four later procedures (addition, decimals, fraction add/subtract, fraction multiply), choose one: (a) include it in the final evaluation split so it has diagnosis numbers, or (b) label it "experimental" in the README, CLI help and browser menu and keep it out of headline claims. Recommendation: (a) for the two fraction procedures because they supply deep paths, (b) for addition and decimals unless (a) is cheap.

C4. One final held-out split, large enough to trust.

Generate a new split final with a new seed and 240 students (same archetype shares), covering every procedure chosen as (a) in C3.
Freeze rules, classifier and queries first. Run final exactly once. Report counts and percentages per archetype, with a simple confidence interval for the headline rates.
These replace all test and test2 numbers in the README. State plainly that test and test2 were used under earlier rule versions.
If the final numbers are worse than dev, report them as they are.

C5. Agent metrics that measure what the agent is for. Keep "problems until correct diagnosis" and add, for every policy over the same students and seeds:

Practice targeting: the share of first-entry opportunities in the session that fall on a true gap skill.
Learning gain (learning variant of the simulator only): change in the hidden proficiency of the true gap skill after the problem budget. State in the README that the learning gain is produced by a simulator that learns from practice by design, so it shows targeting has an effect in the model, not that real children learn faster. Define both metrics in eval/ before looking at results, and log that order in docs/IMPROVEMENT_LOG.md.

C6. Run the language-model agent and record it.

ASK FIRST: needs ANTHROPIC_API_KEY from the author. Never commit the key.
Run both the graph agent and the baseline agent live on the dev students, same model, same prompt, differing only in tools. Record every decision to data/recorded/.
Make --recorded replay work with no key and no network, and label recorded output as recorded.
Add the language-model rows to the agent table next to the rule policies. Report validator rejections and fallbacks.
Add python -m stepwise practice --store <copy> --recorded (or the existing equivalent) to the README as an optional seventh command that shows the agent choosing problems.

C7. Rewrite the headline to match the evidence. After C1 to C6, write the one-sentence result from what the tables actually show. Do not claim the agent is faster unless the numbers say so. Candidates, depending on results: fewer false alarms on fluent students at equal detection; abstention on thin data; earlier evidence through shared skills; more practice on the true gap. Use the same sentence in the README, the report footer, the Devpost text and the video.

5. Phase D: cleanup

D1. Naming. In code, CLI help, README and docs, call the deterministic choosers "policies" and reserve "agent" for the language-model agent. Keep module paths if renaming is risky; fix the user-facing words.

D2. Move the build brief. Move BUILD_BRIEF.md to docs/BUILD_BRIEF.md, update CLAUDE.md, and remove from it the scoring-points table and the remarks about what earlier hackathon winners did. Keep the design rules, architecture and requirements. Mention the brief in the AI-use disclosure.

D3. Appendix for by-construction numbers. Move the eval.fits result, Baseline B (final answers only) and the 14-method tracking comparison out of the README's main results into docs/APPENDIX_EVAL.md, each with one sentence on why the number is weak evidence. Keep one line in the README pointing to it.

D4. Remove stale numbers. Delete the test and test2 agent columns that were produced with three procedures.

D5. Repository size. ASK FIRST: propose removing committed session and truth files that can be regenerated from a seed, keeping the committed stores, the generator, and a small sample (for example five students) for inspection. Add make data to regenerate. Confirm that a clone still runs the quick start and make eval.

D6. Attribution. Make data/curriculum/ATTRIBUTION.md and the README data section meet each source's terms:

Learning Commons Knowledge Graph: CC BY 4.0, with licence link, version, and a note that the data was filtered.
Math Coherence Map (Student Achievement Partners): CC0, credited as a courtesy.
Math learning components (Achievement Network): CC BY 4.0.
Eedi misconceptions: credited as "Eedi Misconceptions Graph v1.0 (c) 2026 Eedi Ltd." with a link to eedi.com.
Illustrative Mathematics: only the IM 360 Scope & Sequence is listed as open (CC BY 4.0). Confirm from A7 that every lesson row comes from an Open download. If any row comes from gated material, remove it and say so.
Standards: the licence varies per row. Record the licence and attribution carried by the Common Core rows actually used.
6. Phase E: additions

In priority order. Stop when time runs out; each is independent.

E1. "Explore it yourself" in the README. Three ready-to-paste Relate CLI commands on a copy of the store, using relate --database <copy> --read-only: the root-cause path, one attempt replayed with its replacements, and one skill's judgement history. Verify each prints sensible output.

E2. Schema figure. One image of the graph model (node types and relationships) near the top of the README, generated from schema.py if practical so it cannot drift.

E3. A real captured session. ASK FIRST: the author works about ten problems in the browser tool. Import the download, commit it as stores/student_captured.rl with mode: captured, and label it everywhere as the author's own session. Add a test that it imports and diagnoses without error.

E4. Hosted practice page. Publish the built web/ tool with GitHub Pages once the repository is public, and link it from the README and Devpost as the working demo. Confirm the page states what is recorded and that nothing leaves the device.

E5. Fewer Mastery versions. ASK FIRST, and only if phases B to D are done. If A6 confirms that most versions repeat the same status, propose writing a new Mastery node only when the status changes, while the current node's evidence links and numbers track the newest window. Check this against design rule 6 (history is kept) with the author before changing anything, then re-run all evaluations and rebuild stores.

E6. Diagnosis in the browser. Only if everything else is finished. Run root_cause in the browser's in-memory Relate graph so the diagnosis appears after a problem without the Python import step. This needs the mastery rules ported to TypeScript with an agreement test against Python, as was done for the step engines.

7. Before submission
Push, confirm CI is green on all three operating systems, including the quick-start job from B2.
Make the repository public and confirm the relate topic. Then run the quick start once from a truly fresh clone on a machine that has never seen the project.
Re-read the hackathon rules page and compare it with the requirements in the brief. Report any difference.
The video and Devpost text use the headline from C7 and state what is real data and what is synthetic.
8. Stop and ask the author when
Any item marked ASK FIRST is reached.
An investigation in Phase A refutes a suspicion in a way that makes a later item pointless. Say so and propose dropping it.
A proof item in Phase C shows the graph adds little or nothing. Do not hide it and do not tune until it looks good. Report it and propose how to word the claim honestly.
A change would require touching a spent split, a truth file from product code, or a design rule.
Remaining work no longer fits before the deadline (Saturday 12 December 2026, 03:00 CET). Proposed order of cuts: E6, E5, E4, E3, D5, C5 learning gain.

Never cut: B1, B2, C1, C2, C4, C6, C7, D6.

9. /goal conditions

Phase A

/goal docs/REVIEW_FINDINGS.md answers items A1 to A7 of STEPWISE_REVIEW_PROMPT.md, each with a command output or code reference shown in this session, and ends with a summary table of suspicion, confirmed or refuted, evidence and proposed action. No file under src/, web/ or queries/ has changed, shown by `git status`.

Phase B

/goal `pytest -q` exits 0 including new tests that freeze time at 2026-12-16 and 2027-06-01 and assert the headline diagnosis on the committed store is unchanged. A CI run that executes the exact README quick-start block from a fresh clone is green on macOS, Linux and Windows, shown by `gh run list` and the job log.

Phase C

/goal `python -m eval.run --split dev` prints the graph method next to the no-paths ablation and the siloed-evidence ablation, and the agent table with practice targeting for every policy and for the recorded language-model agents. `python -m eval.run --split final` has been run exactly once and its table, with counts and percentages per archetype, is shown and written to eval/results.md. The README headline sentence matches those tables, and `pytest -q` exits 0.

Phase D

/goal Items D1 to D6 of STEPWISE_REVIEW_PROMPT.md are done or explicitly deferred by the author in this session. `pytest -q` exits 0, tests/test_docs.py passes against the updated README, `git grep -n "test2"` shows no stale result columns in README.md, and data/curriculum/ATTRIBUTION.md contains the attribution for each source listed in D6.

Phase E

/goal Each of E1 to E4 is either done with its verification output shown in this session or listed as deferred with the reason. `pytest -q` exits 0 and CI is green on all three operating systems.
10. Final report to the author

When all phases are done or deferred, write docs/REVIEW_OUTCOME.md with:

what each Phase A suspicion turned out to be,
before and after numbers for every changed table, with counts,
every item deferred or cut, and why,
anything found along the way that this brief did not anticipate,
the exact headline sentence now used, and the table rows that support it.
