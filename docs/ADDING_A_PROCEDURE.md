# Adding a procedure

A procedure (a written method such as column subtraction) is one Python module. Nothing else in the framework
changes: the importer, classifier dispatch, mastery rules, root-cause query, generator, simulator, validator,
policy and agent tools and report all work from the module's declarations. `tests/test_framework.py` proves this with a toy
procedure defined only inside the test.

## 1. Write the module

Create `src/stepwise/procedures/<name>.py` with a subclass of `stepwise.procedures.base.Procedure`:

| Member | What it declares |
|---|---|
| `id`, `name` | e.g. `"column_addition"`, `"Column addition"` |
| `whole_skill` | skill judged from whole attempts (final answer right or wrong), e.g. `"multi_addition"` |
| `step_kinds` | the closed list of step kinds, e.g. `("add_column", "carry")` |
| `skills_used` | sub-skills its steps exercise (ids from `curriculum/skills.py`) |
| `error_types` | `ErrorTypeDef(id, name, description, points_to)`; always include `E_UNCLASSIFIED` |
| `features` | `FeatureSpec(name, values, multi, description)`: the closed constraint list a policy or the agent may use |
| `bug_models` | `BugModel(name, step_kinds, fn, weight)`: how the simulator produces plausible wrong values |
| `entry_difficulty` | base difficulty level; the validator allows one level above this or above the hardest problem attempted, whichever is higher |

and the methods:

- `describe(operands)`: feature values of a problem (deterministic).
- `random_operands(rng, constraints)`, `valid_operands(operands)`: the generator filters candidates by
  `describe`, so constraints are satisfied by construction.
- `difficulty(problem)`: an integer level.
- `expected_steps(problem, prior_entries=None)`: the ordered steps. With `prior_entries` (latest value per step
  index) each `expected` is the value expected **given what the student already wrote**, or `None` when no
  sensible value exists. This is what keeps one early mistake from being counted again downstream. The list of
  steps never depends on `prior_entries`.
- `classify(step, value, context)`: exactly one error type id for an entry that is wrong given prior. Document
  the rule order in the docstring; ambiguous cases get tests.
- `accepts(step, value, expected)` (optional): override when a step has more than one right answer. The default
  compares normalised values (`007` = `7`, `2.50` = `2.5`); `FractionAddSub` accepts any common denominator up to
  144. The importer, simulator and browser all judge through this hook.
- `final_correct(problem, final_values)`.
- `layout(problem)`: a grid of cells (`{"r", "c", "text"}` or `{"r", "c", "step", "w"}`; `w` widens a text or input
  cell over several columns, for values such as `12.50`) and lines (`{"type": "h", "r", "c0", "c1"}`), which
  the browser renders generically.

Shared error ids must point to the same skills in every procedure (`error_vocabulary` checks this).

## 2. Register it

In `src/stepwise/procedures/__init__.py` add it to the tuple passed to `register`. If it uses new sub-skills,
add them to `curriculum/skills.py` (`SUBSKILLS` with the Common Core standard they are `PART_OF`, and any
`REQUIRES` edges). Tests can instead pass their own registry (`default_registry()` plus the new procedure) to
`import_events`, `validate` and `SimStudent`.

## 3. Test it

Copy the pattern of `tests/test_subtraction.py`: at least 15 problems with hand-checked steps, follow-through
cases for `correct_given_prior`, and two classifier cases per error type plus ambiguous ones. Then
`python -m stepwise show-steps <id> <operands...>` prints the steps for a quick look.

## 4. Browser (optional)

The browser tool renders any `layout()`. To make a procedure workable in the browser, port it to
`web/src/engine/<name>.ts` (steps, classifier, `accepts` if any, layout; optionally `parseOperands` for typed
input such as `1/3 + 1/4` and `describe` for the prompt), register it in `web/src/engine/index.ts`, add an
`<option>` in `web/index.html`, and add problems to `EXTRA` in `src/stepwise/webfixtures.py`. Then
`python -m stepwise export-web-fixtures` and `npm test` check the two implementations agree on every step,
judgement and error type, and `e2e/practice.spec.ts` has one browser run per procedure.

## 5. Simulated students

To include it in the tracking trials, add it to `ALL_PROCEDURES` and `MIX_ALL` in `synth/variants.py` (and any
gap candidates to `GAP_CANDIDATES_ALL`). The classic splits (`dev`, `test`, `test2`) keep the original three
procedures so they reproduce byte for byte.
