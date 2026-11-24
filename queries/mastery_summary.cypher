// mastery_summary: Where does this student stand on every skill?
// Current Mastery per skill (skills without one are `unknown` with 0 evidence),
// with the procedures that exercise each sub-skill.
// Params: $alias
MATCH (k:Skill) WHERE k.kind = 'subskill'
OPTIONAL MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k)
OPTIONAL MATCH (p:Procedure)-[:USES]->(k)
RETURN k.id AS skill, coalesce(m.status, 'unknown') AS status, m.first_entry_accuracy AS accuracy,
       coalesce(m.opportunities, 0) AS opportunities, m.as_of AS as_of, m.repeated_error AS repeated_error,
       coalesce(k.whole_procedure, false) AS whole_procedure, collect(p.id) AS used_by
ORDER BY skill
