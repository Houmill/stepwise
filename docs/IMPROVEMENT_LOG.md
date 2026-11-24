# Improvement log

Rules (BUILD_BRIEF section 21): one change per iteration, hypothesis first, measured on `dev` only
(seed 1101, 30 students), accept only if the target metric improves and no test regresses and no other
reported metric gets clearly worse. `test` is never looked at while iterating.

## Before the loops: design fixes (not tuning)

These were bugs found while building, fixed before any Loop B iteration and before thresholds were touched.

| Date | Problem | Fix | dev graph top-1 / FP |
|---|---|---|---|
| 2026-11-24 | Re-importing a session recomputed mastery at historical times (history rewritten) | Recompute only for attempts new to the store | n/a |
| 2026-11-24 | `root_cause` named the deepest *non-mastered* prerequisite, so a developing `mult_facts_low` (truth "ok") beat the struggling skill above it | Cause = deepest *struggling* sub-skill on the path; developing/unknown below are reported as "possible" / "not enough evidence" | 67% / 89% → 89% / 78% |

## Loop B: diagnosis quality

Metric: graph root-cause top-1 on dev (gap students, n=18). Guard: false-positive rate on no-gap students (n=9).

### Iteration 1 — `repeat_error_count` 3 → 4 — REVERTED
- Hypothesis: the five clean/careless/slow false positives all have 9/12 right (75%, "developing" by accuracy)
  but one error type 3 times in the window; slip noise trips the repeat rule. Raising it to 4 removes them.
- Before (r1): top-1 89% (16/18), top-2 89%, FP 78% (7/9), abstain 67% (2/3), unclassified 8.2%.
- After: top-1 89% (16/18), FP 22% (2/9), abstain 67%, unclassified 8.2%.
- Decision: reverted. The target metric (top-1) did not improve, so the protocol does not allow accepting it,
  even though FP fell sharply. **Flagged for the author** (see "Open decisions").

### Iteration 2 — root cause = lowest-accuracy struggling sub-skill on the path — ACCEPTED (r2)
- Hypothesis: dev-15 (truth `quotient_estimate`) has the path `long_division → quotient_estimate (43%) →
  mult_facts_low (67%, struggling only through the repeat rule)`; "deepest struggling" names the skill with the
  weaker evidence. Choosing the struggling node with the lowest first-entry accuracy (deeper on a tie) names
  the skill the errors concentrate on.
- Change: one clause of `queries/root_cause.cypher` (`reduce` over the struggling indices by accuracy).
- Before: top-1 89% (16/18), FP 78% (7/9), abstain 67%, unclassified 8.2%.
- After: top-1 **94% (17/18)**, top-2 94%, FP 78% (7/9, not higher), abstain 67%, unclassified 8.2%; 198 tests pass.
- Kept; `rules_version` r1 → r2; stores rebuilt.

### Iteration 3 — `repeat_error_count` 3 → 4 on top of r2 — REVERTED
- Hypothesis: as iteration 1; re-measured so the author has numbers on the current rules.
- Before (r2): top-1 94% (17/18), FP 78% (7/9).
- After: top-1 94% (17/18), FP 22% (2/9), abstain 67%; dev-24 moves from a wrong name to "nothing named".
- Decision: reverted (top-1 unchanged). Loop stopped after 3 iterations to report to the author.

### Author decision (2026-11-24) — `repeat_error_count` 3 → 4 — ACCEPTED (r3)
- The author reviewed iterations 1 and 3 and accepted the change outside the Loop B rule (which only lets a
  change in when top-1 improves): it cuts false positives sharply at equal top-1.
- Before (r2): top-1 94% (17/18), FP 78% (7/9), abstain 67%, unclassified 8.2%.
- After (r3): top-1 94% (17/18), top-2 94%, FP **22% (2/9)**, abstain 67%, unclassified 8.2%; 204 tests pass.
- `rules_version` r2 → r3; stores rebuilt. The example single-gap store is now dev-18 (dev-11's long division is
  no longer judged struggling under r3; `build-stores` picks the first single-gap `sub_regroup` student whose
  diagnosis traces long division to `sub_regroup`). The repeated-error test now reads the threshold from the
  config and checks the boundary (n repeats struggling, n−1 not).
- Remaining failures: dev-06, dev-17 (careless, false positives), dev-24 (`zero_in_quotient`, too little
  evidence, nothing named), dev-26 (thin student with a real gap, named rather than abstaining).

## Agent runs (no loop yet)

`python -m eval.run --split dev --agents` on r3 (18 gap students, budget 24, stable = 3 in a row), deterministic
policies only (no API key available): graph-rules median 3.5 problems to stable (final top-1 15/18), baseline-rules 5.0 (17/18),
random 8.5, fixed sequence 9.0. Loop C (LLM prompt changes) needs live runs and has not started.
