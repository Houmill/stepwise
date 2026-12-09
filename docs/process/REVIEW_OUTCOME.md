# Review outcome (STEPWISE_REVIEW_PROMPT.md, 2026-11-25)

This is the final report for the stepwise review. The evidence for each item is in [REVIEW_FINDINGS.md](REVIEW_FINDINGS.md) (Phase A), in
[IMPROVEMENT_LOG.md](../IMPROVEMENT_LOG.md) (from "Review Phase C" onwards) and in the commits named after their item
ids. Every student in every table is synthetic.

## 1. What each Phase A suspicion turned out to be

| Item | Suspicion | Outcome | What was done |
|---|---|---|---|
| A1 | Staleness uses the wall clock, so on 16 December everything becomes unknown | **Refuted.** Staleness is measured from the attempt's `ended_at`, and product code never reads the clock | B1: frozen-clock tests (2026-12-16, 2027-06-01); diagnosis and report print their as-of date. `--now` dropped |
| A2 | The quick start fails on stock macOS Python 3.9 | **Confirmed.** Only the project's own `requires-python >= 3.10` blocked it | B2: Python 3.9 supported; CI runs 3.9 and 3.11 and runs the README quick start from a fresh clone on macOS, Linux and Windows |
| A3 | Baseline A always names a skill, so its false-positive rate is high by construction | **Largely confirmed** (10 of 12 dev no-gap or thin students) | C1: a thresholded Baseline A and a no-paths ablation; the original is relabelled "names any skill below mastered" |
| A4 | The agent metric scores every policy with the same graph diagnosis | **Confirmed** | C5: practice on the true gap for every policy, plus learning gain on the learning simulator; the README says policies differ only in which problem they choose |
| A5 | Paths are nearly all one hop, and the simulator treats skills independently | **Refuted on both counts.** 9 of 18 correct dev causes lie two or more hops deep; `PROPAGATION = 0.25` | C3: dev-22 (three hops) became the second worked example; the circularity is stated in the limits |
| A6 | Most Mastery versions repeat the same status | **Confirmed**: 4,304 of 5,128 (84%), all caused by the r5 renewal rule | E5 declined by the author (r5 kept). README limit added, with the count re-checked on the current `class.rl` |
| A7 | Some rows come from gated or unlicensed downloads | **Refuted.** Every row is from the Open-only full export and is CC BY 4.0; lessons are the IM 360 scope and sequence only | D6: per-source attribution (below) |

## 2. Before and after, for every table that changed

**Diagnosis (README headline table).**

- **Before:** 30 students per split, three procedures. dev was used for tuning, test was run under r3 and test2 under r4.
- **After:** the split `final` (240 students, five procedures), run once with r5 frozen at 24bd5b6.

| method | before: top-1 dev / test / test2 | before: false alarms (of 9 each) | before: abstains (of 3 each) | after (final): top-1 of 144 | after: false alarms of 72 | after: abstains of 24 |
|---|---|---|---|---|---|---|
| graph (`root_cause`) | 17 / 17 / 18 (94%, 94%, 100%) | 2 / 1 / 1 | 2 / 3 / 3 | 129 (90%; 95% CI 84–94%) | 26 (36%; 26–48%) | 20 (83%; 64–93%) |
| no-paths ablation (new) | not measured | — | — | 130 (90%) | 26 (36%) | 20 (83%) |
| Baseline A, thresholded (new) | not measured | — | — | 131 (91%; 85–95%) | 11 (15%; 9–25%) | 20 (83%) |
| Baseline A, any skill below mastered | 18 / 18 / 18 | 7 / 9 / 9 | 0 / 0 / 0 | 142 (99%) | 66 (92%) | 0 |
| Baseline B, final answers (moved to the appendix) | 0 / 0 / 0 | 9 / 9 / 9 | 0 / 0 / 0 | 0 | 72 (100%) | 3 (12%) |

**Change in the claim.**
- **Before:** the README presented the graph's low false-alarm rate (11% on both held-out splits) as its advantage over Baseline A.
- **After:**
  - A per-skill rule with the same evidence thresholds matches the graph's accuracy and raises fewer false alarms (15% against 36%).
  - The graph's false-alarm rate on the final split is higher than on dev (36% against 22%), mostly on careless students (23 of 36). This was predicted before the run, from the tuning split base-a.

**Next-problem policies** (gap students, budget 24).
- **Before:** the medians and "ends correct" for dev, test and test2. The test and test2 runs offered three procedures and had not been rerun since four more were added.
- **After:** the final split, plus "stable" counts and practice on the gap.

| policy | before: median dev / test / test2 | before: ends correct (of 18) | after (final): stable of 144, median | after: ends correct of 144 | after: practice on gap |
|---|---|---|---|---|---|
| graph rules | 7.0 / 6.0 / 4.5 | 17 / 18 / 18 | 122, 7.0 | 117 | 21% (6,625 / 31,291) |
| final-answers rules | 5.0 / 6.0 / 5.5 | 17 / 18 / 17 | 84, 13.0 | 82 | 11% (2,873 / 26,351) |
| random | 21.5 / 6.0 / 9.0 | 9 / 15 / 18 | 89, 18.0 | 91 | 7% |
| fixed sequence | 8.0 / 6.0 / 10.0 | 15 / 15 / 17 | 83, 17.0 | 83 | 9% |

**Where the policies' gaps differ.** The final-answers and fixed policies cannot offer fraction problems, so they never reach the 37 fraction-only gaps. Restricted to the 96 gaps that every policy can reach (a post-hoc breakdown), the graph policy reaches a stable diagnosis for 84 students against 76, with a median of 6 problems against 7. On dev it is slower (7.0 against 5.0).

**New tables.**
- **dev diagnosis with ablations (C1):** the graph, the no-paths ablation and thresholded Baseline A each score 17/18. False alarms are 2/9, 2/9 and 1/9.
- **Shared against siloed evidence (C2).**
  - On dev the effect is small and goes both ways: stable sooner for 2 students, later for 1.
  - On final, shared evidence judged the gap sooner for 28 of 144 students and later for none. It made the diagnosis stable sooner for 28 and later for 3.
- **Learning gain (C5, learning-a, n=24):** graph rules +0.415 median against +0.389 for the final-answers rules. The graph policy's lead comes only from gaps in procedures that the final-answers policy never offers.

**Moved, not changed** (D3, to [APPENDIX_EVAL.md](../APPENDIX_EVAL.md), each with why it is weak evidence):
- misconception fits (rerun: recall 100% on every split);
- Baseline B;
- the fourteen-rule tracking comparison (held-out r4 +0.517, T1a +0.610, T1c +0.612, BKT +0.130).

**Removed** (D4): the test and test2 agent sections, which used three procedures.

## 3. Deferred or cut, and why

| Item | Status | Reason |
|---|---|---|
| B1 `--now` flag and default change | dropped | A1 refuted the suspicion; the frozen-clock tests and the as-of line were kept |
| C2 over the policies' problem sequences | not run | It was not in the C2 definitions written before the numbers. Adding it afterwards needs the author's decision |
| C6 live language-model agent run | merged into Experiment 6 of STEPWISE_EXPERIMENTS_PROMPT.md (author's decision) | It runs after the review: dev-18 first with a cost stop, then a six-student illustration with no table row |
| D1–D6 one commit per item | one commit (`7145d8d`) plus a D5 fix (`f7d4a23`) | Several files carry changes for more than one item; the commit message lists each |
| D5 history rewrite | not done (author's decision) | The held-out files are removed from the checkout only; git history keeps them |
| E3 captured session | **deferred by the author** ("skip for now, I will do it later") | It needs the author to work about ten problems in the browser |
| E4 hosted page | **prepared, not published** | The repository is still private, and the brief says to publish once it is public. The workflow, the notice and the network test are in place; the README and Devpost link wait for a live page |
| E5 fewer Mastery versions | **declined by the author** (keep r5) | The rules are frozen after the final run, and design rule 6 keeps each window. The 84% is stated in the limits |
| E6 diagnosis in the browser | not started | "Only if everything else is finished"; it is first in the cut order |
| Pre-submission (section 7) | open | It needs the author's outward-facing steps: make the repository public, confirm the relate topic, a fresh machine, the rules page, the video and Devpost |

## 4. Found along the way, not anticipated by the brief

- **Windows line endings.** On Windows the generator wrote CRLF and git checked the data out with CRLF, so the byte-exact manifest check failed on Windows CI only. The generator now writes LF bytes, and `.gitattributes` marks the data `-text`. No evaluated byte changed.
- **The Coherence Map is CC0, but its export rows carry Learning Commons' CC BY 4.0.** ATTRIBUTION.md now lists each source under its own licence rather than one licence for the whole slice.
- **Possible conflict in the Learning Commons terms.** learningcommons.org terms s.4.2(a) forbid reproducing or modifying "Services", which they define to include data. Section 3.3 puts Content under its own open licences. For redistributed export files the two read against each other. This is open for the author, and possibly a question for support@learningcommons.org.
- **A duplicate brief.** `RELATE_BUILD_PROMPT.md` was a byte-identical copy of the build brief, including its scoring table. It was removed.
- **Python 3.9 on Ubuntu.** GitHub's Ubuntu 26.04 image has no Python 3.9 build, so the 3.9 jobs run on ubuntu-24.04.
- **The Relate WebAssembly bundle contains a sample-data URL** (`data.neo4j.com`). Its imports include no network function, and the browser test shows the page makes no request after loading.
- **README length.** The README sits at its 300-line limit. Every addition in phases C to E needed an equal cut.
- **Measurements.** The no-paths ablation equals the graph on every headline column, which was predicted before running. The false-alarm rate on final (36%) is above dev's (22%), predicted from base-a and not tuned.

## 5. The headline now used

README, teacher report footer and `src/stepwise/headline.py` (a test checks that the README and the report carry the same sentence):

> On 240 held-out synthetic students, Stepwise names the true gap as often as a careful per-skill rule (90% against
> 91%) but raises more false alarms on careless students (36% against 15%); what the graph adds is the
> prerequisite path with its evidence, earlier judgements because every procedure feeds the same skills (sooner for
> 28 of 144 students, later for none), and practice that follows the gap into other procedures (a stable diagnosis
> for 122 of 144 students against 84).

The rows that support it (split `final`, run once; eval/results.md):

| claim | row |
|---|---|
| 90% against 91% | graph top-1 129/144; Baseline A thresholded 131/144 |
| 36% against 15% | graph false alarms 26/72 (careless 23/36); Baseline A thresholded 11/72 |
| sooner for 28 of 144, later for none | `eval.silos --split final`, paired count: shared evidence leaves `unknown` sooner for 28, later for 0 |
| 122 of 144 against 84 | policies: graph rules stable 122/144; final-answers rules 84/144 |
