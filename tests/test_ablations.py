"""Review items C1 and C2: the ablations in eval/ use the product's statuses and stores unchanged."""

from eval.ablations import baseline_a_thresholded, no_paths
from eval.silos import attempts_in_order, procedure_of
from stepwise.diagnosis import diagnose
from stepwise.graph.importer import read_events
from stepwise.graph.store import open_store
from stepwise.synth.generator import SYNTH_DIR


def test_no_paths_names_every_struggling_sub_skill_weakest_first(store_copy):
    with open_store(store_copy("student_single_gap.rl"), read_only=True) as c:
        np_, d = no_paths(c, "dev-18"), diagnose(c, "dev-18")
        thresholded = baseline_a_thresholded(c, "dev-18")
    assert np_ == ["sub_regroup"]  # long_division etc. are whole-procedure skills, never candidates
    assert d.top[:1] == np_[:1]
    assert thresholded[:1] == ["sub_regroup"]


def test_thin_data_student_gets_nothing_from_the_thresholded_baseline(store_copy):
    with open_store(store_copy("student_thin_data.rl"), read_only=True) as c:
        assert baseline_a_thresholded(c, "dev-09") == [] and no_paths(c, "dev-09") == []


def test_silos_split_a_session_into_its_attempts_in_order():
    events = read_events(SYNTH_DIR / "dev" / "dev-18.jsonl")
    attempts = attempts_in_order(events)
    assert sum(len(a) for a in attempts) == len(events)
    assert all(len({e["attempt_id"] for e in a}) == 1 for a in attempts)
    assert [a[0]["attempt_id"] for a in attempts] == list(dict.fromkeys(e["attempt_id"] for e in events))
    assert {procedure_of(a) for a in attempts} == {"long_division", "subtraction", "multiplication"}


def test_practice_on_gap_counts_only_policy_chosen_problems_and_sim_is_the_one_passed():
    import dataclasses
    from eval.agents import practice_on_gap
    from stepwise.agent.policies import GraphRulesPolicy
    from stepwise.agent.session import run_session
    from stepwise.synth.generator import SimStudent, load_truths
    truth = next(t for t in load_truths("dev") if t.alias == "dev-18")
    gap = truth.gaps[0]
    learner = dataclasses.replace(truth, learning={gap: 0.5}, learn_to=0.85)
    sim = SimStudent(learner)
    with open_store(":memory:") as c:
        run_session(c, learner, GraphRulesPolicy(), budget=4, sim=sim)
        counts = practice_on_gap(c, "dev-18-graph-rules-a001", {gap})
        everything = practice_on_gap(c, "none", {gap})
    assert 0 < counts["gap"] <= counts["all"] < everything["all"]  # the fixed first problem is excluded
    assert sim.p[gap] > truth.effective[gap]  # the evaluation reads the simulator that was used
