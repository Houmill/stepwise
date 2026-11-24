// skill_timeline: How has one skill's judgement changed?
// The SUPERSEDES chain of Mastery nodes for one skill, oldest to newest, with
// the number of evidence entries each judgement is BASED_ON.
// Params: $alias, $skill
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(:Skill {id: $skill})
OPTIONAL MATCH (m)-[:SUPERSEDES]->(prev:Mastery)
OPTIONAL MATCH (m)-[:BASED_ON]->(e:Entry)
RETURN m.id AS mastery, m.status AS status, m.as_of AS as_of, m.opportunities AS opportunities,
       m.first_entry_accuracy AS accuracy, m.repeated_error AS repeated_error, m.current AS current,
       prev.id AS supersedes, count(e) AS evidence
ORDER BY as_of, mastery
