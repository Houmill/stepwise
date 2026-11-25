// behaviour_summary: How did the student enter first entries on steps exercising one skill?
// The derived behaviour measures (event format 2) of every first entry on steps that exercise $skill.
// Entries from format-1 sessions have none of these properties and come back with nulls.
// Params: $alias, $skill
MATCH (:Student {alias: $alias})-[:MADE]->(:Attempt)-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(:Skill {id: $skill})
MATCH (s)-[:HAS_ENTRY]->(e:Entry {is_first: true})
RETURN e.id AS entry, s.kind AS step_kind, e.latency_first_key_ms AS latency, e.z_latency AS z,
       e.edits_before_commit AS edits, e.changed_before_commit AS changed, e.after_feedback AS after,
       e.away_ms AS away, e.idle_flag AS idle
ORDER BY entry
