// skill_timeline: How has one skill's judgement changed?
// The SUPERSEDES chain of Mastery nodes for one skill, oldest to newest, with
// the number of evidence entries each judgement is BASED_ON.
// Order is the version number (seq; stores written before seq existed: the number at
// the end of the id), not as_of: versions can share an as_of, and ids sort as text.
// In a teacher store only current versions keep their BASED_ON entries; older versions
// carry the count as evidence_count.
// Params: $alias, $skill
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery)-[:OF]->(:Skill {id: $skill})
OPTIONAL MATCH (m)-[:SUPERSEDES]->(prev:Mastery)
OPTIONAL MATCH (m)-[:BASED_ON]->(e:Entry)
WITH m, prev, count(e) AS linked
RETURN m.id AS mastery, coalesce(m.seq, toInteger(last(split(m.id, ':')))) AS seq,
       m.status AS status, m.as_of AS as_of, m.opportunities AS opportunities,
       m.first_entry_accuracy AS accuracy, m.repeated_error AS repeated_error, m.current AS current,
       prev.id AS supersedes, coalesce(m.evidence_count, linked) AS evidence
ORDER BY seq
