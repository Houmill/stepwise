// known_misconceptions: Which published misconceptions could explain the errors behind this judgement?
// For the student's current judgement of $skill: the error types on its evidence entries and, for each, the
// misconceptions (Eedi Misconceptions Graph via Learning Commons, CC BY 4.0) that this project matched to it
// by hand (src/stepwise/curriculum/misconceptions.py). strength: same = the wording describes exactly the
// pattern; close = a broader statement of it. An error type can have several: the classifier names the error
// type, not which misconception produced it. Error types with no published match return no row.
// Params: $alias, $skill
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(:Skill {id: $skill})
MATCH (m)-[:BASED_ON]->(e:Entry)-[:SHOWS]->(t:ErrorType)
WITH t, count(DISTINCT e) AS entries
MATCH (t)-[x:MATCHES]->(mc:Misconception)
RETURN t.id AS error_type, entries, mc.description AS misconception, x.strength AS strength,
       x.bug_models AS patterns, mc.source AS source, mc.publisher_id AS publisher_id
ORDER BY entries DESC, error_type, strength DESC, misconception
