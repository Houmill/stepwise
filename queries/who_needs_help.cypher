// who_needs_help: Which students need help first? (teacher store)
// Students ordered by the number of sub-skills they are currently `struggling`
// with that are prerequisites of something (REQUIRES targets), then by the
// number of struggling skills overall. The caller adds each student's top
// root cause and its evidence via root_cause.
// Params: none
MATCH (st:Student)
OPTIONAL MATCH (st)-[:HAS]->(m:Mastery {current: true, status: 'struggling'})-[:OF]->(k:Skill)
WITH st, collect(k) AS ks
WITH st, ks,
     [k IN ks WHERE coalesce(k.whole_procedure, false) = false AND EXISTS { MATCH (:Skill)-[:REQUIRES]->(k) }] AS prereqs
RETURN st.alias AS alias, size(prereqs) AS struggling_prerequisites, [k IN prereqs | k.id] AS prerequisites,
       size(ks) AS struggling_total
ORDER BY struggling_prerequisites DESC, struggling_total DESC, alias
