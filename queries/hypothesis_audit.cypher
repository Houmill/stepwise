// hypothesis_audit: What did the agent suspect, on what evidence, how was it tested, how did it turn out?
// Every Hypothesis node, oldest first: the skill it is about, the entries it rests on, the probe attempt
// that tested it and the outcome set by the fixed rule (src/stepwise/agent/hypotheses.py).
// Params: none
MATCH (h:Hypothesis)
OPTIONAL MATCH (h)-[:ABOUT]->(k:Skill)
OPTIONAL MATCH (h)-[:TESTED_BY]->(a:Attempt)-[:ON]->(p:Problem)
WITH h, k, a, p
OPTIONAL MATCH (h)-[:RESTS_ON]->(e:Entry)
OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
WITH h, k, a, p, e, t
ORDER BY e.at
WITH h, k, a, p,
     collect(CASE WHEN e IS NULL THEN NULL ELSE
       {entry: e.id, value: e.value, expected: e.expected_given_prior, error: t.id} END) AS rests_on
RETURN h.id AS hypothesis, h.student AS student, h.at AS at, h.agent AS agent, k.id AS skill,
       h.rationale AS rationale, rests_on, a.id AS probe_attempt, p.id AS probe_problem,
       a.final_correct AS probe_final_correct, h.outcome AS outcome,
       h.probe_opportunities AS probe_opportunities, h.probe_right AS probe_right,
       h.probe_matching_errors AS probe_matching_errors
ORDER BY at, hypothesis
