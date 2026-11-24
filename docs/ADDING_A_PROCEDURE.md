# Adding a procedure

A procedure (a written method such as column subtraction) is one Python module. Nothing else in the framework
changes: the importer, classifier dispatch, mastery rules, root-cause query, generator, simulator, validator,
agent tools and report all work from the module's declarations. `tests/test_framework.py` proves this with a toy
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
| `features` | `FeatureSpec(name, values, multi, description)`: the closed constraint list the agent may use |
| `bug_models` | `BugModel(name, step_kinds, fn, weight)`: how the simulator produces plausible wrong values |
| `entry_difficulty` | level a new student may start at; the validator allows +1 above the hardest attempted |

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
- `final_correct(problem, final_values)`.
- `layout(problem)`: a grid of cells (`{"r", "c", "text"}` or `{"r", "c", "step", "w"}`) and lines (`{"type": "h", "r", "c0", "c1"}`), which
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

The browser tool renders any `layout()`. To make a procedure workable in the browser, port `expected_steps` to
`web/src/procedures/` and add it to `python -m stepwise export-web-fixtures`; `web/test/engines.test.ts`
then checks the two implementations agree.
