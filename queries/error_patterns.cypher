// error_patterns: Which errors does this student repeat?
// Error types seen on at least $min_attempts different attempts (default 3),
// with the skills each points to, the number of entries and attempts showing
// it, and when it was last seen. E_UNCLASSIFIED is included: a high count is a
// finding about the classifier, not about the student.
// Params: $alias, $min_attempts
MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:HAS_STEP]->(:Step)-[:HAS_ENTRY]->(e:Entry)-[:SHOWS]->(t:ErrorType)
WITH t, count(e) AS entries, count(DISTINCT a) AS attempts, max(e.at) AS last_seen
WHERE attempts >= $min_attempts
OPTIONAL MATCH (t)-[:POINTS_TO]->(k:Skill)
RETURN t.id AS error_type, t.name AS name, collect(k.id) AS points_to, entries, attempts, last_seen
ORDER BY attempts DESC, error_type
