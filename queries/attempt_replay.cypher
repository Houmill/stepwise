// attempt_replay: What exactly happened in one attempt?
// The attempt's steps in order, each with every entry committed on it (in time
// order), whether each entry replaced an earlier one, both correctness notions
// and the error type shown.
// Params: $attempt
MATCH (a:Attempt {id: $attempt})-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill)
OPTIONAL MATCH (s)-[:HAS_ENTRY]->(e:Entry)
OPTIONAL MATCH (prev:Entry)-[:REPLACED_BY]->(e)
OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
WITH a, s, k, e, prev, t ORDER BY s.index, e.at
RETURN s.index AS step, s.kind AS kind, k.id AS skill, s.expected_abs AS expected,
       collect(CASE WHEN e IS NULL THEN NULL ELSE
         {entry: e.id, value: e.value, at: e.at, ms_since_prev: e.ms_since_prev,
          replaces: prev.id, is_first: e.is_first, correct_abs: e.correct_abs, correct_given_prior: e.correct_given_prior,
          expected_given_prior: e.expected_given_prior, error: t.id, idle: e.idle_flag} END) AS entries
ORDER BY step
