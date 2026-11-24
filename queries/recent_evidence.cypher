// recent_evidence: What did the student write on steps exercising one skill?
// The most recent first entries on steps that exercise $skill, newest first,
// with the procedure, step kind, value, expected value (given prior) and error.
// Params: $alias, $skill, $limit
MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(:Skill {id: $skill})
MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
MATCH (a)-[:ON]->(p:Problem)
OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
RETURN e.id AS entry, e.at AS at, p.procedure AS procedure, p.operands AS operands, s.kind AS step_kind,
       e.value AS value, e.expected_given_prior AS expected, e.correct_given_prior AS correct, t.id AS error
ORDER BY at DESC, entry
LIMIT $limit
