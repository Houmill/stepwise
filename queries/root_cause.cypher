// root_cause: Why is this student struggling?
// For each skill the student is currently `struggling` with, follow REQUIRES
// (bounded, *0..8, the skill itself included) to every `deepest` prerequisite:
// one that is not `mastered` and has no non-mastered prerequisite beneath it.
// A skill without a current Mastery node counts as `unknown`.
// On that path, `cause` is the `struggling` sub-skill with the lowest
// first-entry accuracy, the deeper one on a tie (whole-procedure skills such
// as long_division are never a cause). When the
// deepest prerequisite is `unknown` it is returned as "not enough evidence", and
// when it is only `developing` it is a possible contributor; neither is named as
// the cause. `cause` is null when no sub-skill on the path is struggling.
// Evidence = the wrong entries the cause's current Mastery is BASED_ON (in a
// teacher store there are no Step nodes; the entry carries its step kind).
// recent_only (rules r6): the cause struggles in its recent window, but its accuracy over all practice
// does not agree (fewer than 6 opportunities, or above 60%), so the diagnosis lists it to watch, not as
// the cause. Judgements written before r6 carry no all-time numbers and are not held back. The 6 and
// 0.60 are min_opportunities and cause_max_alltime_accuracy in rules/config.json (a test keeps them equal).
// Params: $alias
MATCH (st:Student {alias: $alias})-[:HAS]->(:Mastery {current: true, status: 'struggling'})-[:OF]->(s:Skill)
MATCH path = (s)-[:REQUIRES*0..8]->(deep:Skill)
WHERE coalesce(deep.whole_procedure, false) = false
WITH st, s, deep, path,
     [n IN nodes(path) | coalesce(head([(st)-[:HAS]->(m:Mastery {current: true})-[:OF]->(n) | m.status]), 'unknown')] AS statuses,
     [n IN nodes(path) | coalesce(head([(st)-[:HAS]->(m:Mastery {current: true})-[:OF]->(n) | m.first_entry_accuracy]), 1.0)] AS accs
WITH st, s, deep, path, statuses, accs, statuses[size(statuses) - 1] AS deep_status
WHERE deep_status <> 'mastered'
  AND NOT EXISTS {
    MATCH (deep)-[:REQUIRES*1..8]->(x:Skill)
    WHERE NOT EXISTS { MATCH (st)-[:HAS]->(:Mastery {current: true, status: 'mastered'})-[:OF]->(x) }
  }
WITH st, s, deep, deep_status, path, statuses, accs,
     [i IN range(0, size(statuses) - 1)
        WHERE statuses[i] = 'struggling' AND NOT coalesce(nodes(path)[i].whole_procedure, false)] AS idx
WITH st, s, deep, deep_status, path, statuses,
     reduce(best = -1, i IN idx | CASE WHEN best < 0 OR accs[i] <= accs[best] THEN i ELSE best END) AS cause_at
WITH st, s, deep, deep_status, path, statuses, cause_at,
     CASE WHEN cause_at < 0 THEN NULL ELSE nodes(path)[cause_at] END AS cause
OPTIONAL MATCH (st)-[:HAS]->(cm:Mastery {current: true})-[:OF]->(cause)
OPTIONAL MATCH (cm)-[:BASED_ON]->(e:Entry {correct_given_prior: false})
OPTIONAL MATCH (stp:Step)-[:HAS_ENTRY]->(e)
OPTIONAL MATCH (e)-[:SHOWS]->(et:ErrorType)
WITH s, deep, deep_status, path, statuses, cause_at, cause, cm, e, stp, et
ORDER BY e.at
WITH s, deep, deep_status, path, statuses, cause_at, cause, cm,
     collect(CASE WHEN e IS NULL THEN NULL ELSE
       {entry: e.id, value: e.value, expected: e.expected_given_prior, step: stp.id,
        step_kind: coalesce(stp.kind, e.step_kind), error: et.id, at: e.at} END) AS evidence
RETURN s.id AS struggling, cause.id AS cause, cause.name AS cause_name, cause_at AS cause_depth,
       deep.id AS deepest, deep.name AS deepest_name, deep_status,
       [n IN nodes(path) | n.id] AS path, statuses,
       cm.id AS mastery, cm.as_of AS as_of, cm.first_entry_accuracy AS accuracy, cm.opportunities AS opportunities,
       cm.alltime_accuracy AS alltime_accuracy, cm.alltime_opportunities AS alltime_opportunities,
       CASE WHEN cause IS NULL THEN NULL WHEN cm.alltime_accuracy IS NULL THEN false
            ELSE NOT (coalesce(cm.alltime_opportunities, 0) >= 6 AND cm.alltime_accuracy <= 0.60) END AS recent_only,
       evidence
ORDER BY struggling, deepest, cause
