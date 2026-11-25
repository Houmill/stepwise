# Behaviour and agent experiments

Brief: [STEPWISE_EXPERIMENTS_PROMPT.md](../STEPWISE_EXPERIMENTS_PROMPT.md). Behaviour is **recorded and analysed
only**: no mastery rule, diagnosis or policy reads it (tested in `tests/test_behaviour.py`). Participants are adults;
nothing here is data about students or children.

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

## Experiment 0: instrumentation (no participants)

Run on 2026-11-25: `cd web && npm run instrument` (Playwright, headless Chromium 159 on one Mac; two problems of
each of the seven procedures, one with end feedback and one with step feedback, per input method), then
`python -m eval.instrumentation`. The driver waits 150, 400 or 800 ms between focusing a box and the first key,
100 ms between keys, edits every fourth box (digit, delete, digit), and hides the tab for 1,000 ms on one box per
procedure. Touch is Chromium's mobile emulation (coarse pointer, taps), and the hidden tab is emulated in the page
(headless Chromium never hides a page): neither is a real phone or a real tab switch.

Timing error = captured interval − driver interval, in ms (driver clock read before each action):

| input | interval | n | median abs | 95th pct abs | max abs | mean (bias) |
|---|---|---|---|---|---|---|
| keyboard | focus to first key | 70 | 4 | 5 | 9 | +4 |
| keyboard | first key to commit | 77 | 1 | 2 | 3 | -1 |
| keyboard | between keys | 91 | 0 | 2 | 4 | -0 |
| keyboard | hidden-tab time (`away_ms`) | 7 | 3 | 6 | 6 | -3 |
| keyboard | focus to first key, with a hidden tab | 7 | 8 | 10 | 10 | +8 |
| touch | focus to first key | 70 | 4 | 5 | 6 | +4 |
| touch | first key to commit | 77 | 1 | 2 | 3 | -1 |
| touch | between keys | 92 | 1 | 1 | 2 | -0 |
| touch | hidden-tab time (`away_ms`) | 7 | 3 | 4 | 4 | -3 |
| touch | focus to first key, with a hidden tab | 7 | 7 | 9 | 9 | +7 |

| input | `session_start.input` | edits counted right | changed-before-commit right |
|---|---|---|---|
| keyboard | `keyboard` | 77/77 | 77/77 |
| touch | `touch` | 77/77 | 77/77 |

Events per problem (all events of the attempt, behaviour included; mean over problems):

| procedure | feedback | problems | entries per problem | events per problem |
|---|---|---|---|---|
| addition | end | 2 | 4.0 | 24.0 |
| addition | step | 2 | 5.0 | 34.0 |
| decimals | end | 2 | 4.5 | 26.5 |
| decimals | step | 2 | 6.0 | 36.0 |
| fraction_addsub | end | 2 | 7.0 | 39.0 |
| fraction_addsub | step | 2 | 7.0 | 42.0 |
| fraction_multiply | end | 2 | 4.0 | 24.0 |
| fraction_multiply | step | 2 | 4.0 | 28.0 |
| long_division | end | 2 | 10.0 | 55.5 |
| long_division | step | 2 | 8.0 | 51.0 |
| multiplication | end | 2 | 3.0 | 18.0 |
| multiplication | step | 2 | 8.0 | 52.5 |
| subtraction | end | 2 | 3.0 | 18.0 |
| subtraction | step | 2 | 3.5 | 24.0 |

Store size, the same session imported without (format 1) and with behaviour:

| input | attempts | entries | bytes without | bytes with | extra bytes per entry |
|---|---|---|---|---|---|
| keyboard | 14 | 77 | 729,088 | 798,720 | 904 |
| touch | 14 | 77 | 737,280 | 806,912 | 904 |

**Decision.** Nothing is too noisy to use at this level: every timing error is at most 10 ms, against
scripted think times of 150 to 800 ms, and hidden-tab time is
removed from the latency (the errors with a hidden tab stay under 10 ms). The positive bias on focus to first key
(+4 ms) is the driver's own dispatch time of a key. Two limits stay: this is the timing of an automated browser,
not of people on their own devices, and real on-screen keyboards (autocorrect, predictive text) were not tested.
Behaviour adds about 900 bytes per entry to a student store.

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

Code: eval/behaviour.py, reading from Relate stores built by the importer, run as python -m eval.behaviour --stores <dir>, writing eval/behaviour_results.md.

### Operational definitions (written with the plan, before any pilot data)

These fill in what section 6 leaves open. Anything added after pilot data exists is labelled *post hoc*.

- **Participants and exclusions.** One participant = one student alias. Warm-up = attempts marked
  `"block": "warmup"` in `attempt_start` (the study mode writes this; without the mark, a participant's first three
  attempts by start time). Excluded everywhere: warm-up attempts, entries with `away_ms > 0`, entries with
  `idle_flag`. "First entry" = the first entry on a step (`is_first`); "wrong" = `correct_given_prior` false.
- **Effect, interval, direction.** Each hypothesis gives one effect per participant; the reported effect size is
  the mean over participants, with a 95% percentile bootstrap interval over participants (2,000 resamples, seed
  20261212) and "k of n" participants whose own effect is in the predicted direction (strictly). A participant
  without data for both sides of a comparison does not count for that hypothesis; n is reported.
- **H0.** First entries on steps that exercise `mult_facts_high` (tables 6 to 9) against `mult_facts_low` (2 to
  5): per participant, median `latency_first_key_ms` high minus low (ms); predicted > 0. H0 *appears* if the mean
  is positive and its interval excludes 0; if not, no other timing result (H1, H3, H5) is interpreted.
- **H1.** First entries with a `z_latency`: per participant, mean z of wrong minus mean z of right (predicted
  > 0), and the AUC of z for telling wrong from right (Mann–Whitney; predicted > 0.5), both reported.
- **H2.** First entries: per participant, error rate with `edits_before_commit > 0` minus error rate without, in
  percentage points; predicted > 0.
- **H3.** Step-feedback attempts, entries (first or not) with a `z_latency` and `after_feedback` right or wrong:
  per participant, mean z after wrong minus mean z after right; predicted > 0.
- **H4.** Rapid run = three or more entries on one step of a step-feedback attempt, each committed within
  5,000 ms (`t`) of the one before. Per participant: number of runs in step mode and in end mode, and the share of
  runs whose last entry is right (`correct_given_prior`) minus the participant's first-entry correct rate in
  step mode; predicted > 0.
- **H5.** Main block split in two halves by attempt order (first 12 and last 12 attempts after warm-up). A
  sub-skill is *correct* in the first half for a participant when it has at least 3 first entries there, all right;
  it is *slow* when their median `z_latency` is above 0, else *fast*. Per participant: second-half error rate on
  first entries of slow-correct sub-skills minus that of fast-correct ones (percentage points); predicted > 0.
- **H6** is scored in Experiment 5b, not by `eval/behaviour.py`: per participant, the share of the sub-skills the
  agent names (up to three) that have at least one wrong first entry in the second half, with the behaviour tool
  minus without; predicted > 0.
