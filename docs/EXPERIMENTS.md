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
