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
