// known_misconceptions: Which published misconceptions explain the errors behind this judgement?
// For the student's current judgement of $skill, over the wrong entries it is BASED_ON:
//   fitting_entries  entries that a bug model matched to the misconception reproduces exactly (Entry-[:FITS]->)
//   matched_entries  entries whose error type MATCHES the misconception (it is one possible explanation)
// Misconceptions (Eedi Misconceptions Graph via Learning Commons, CC BY 4.0) are matched to bug models by hand
// in src/stepwise/curriculum/misconceptions.py; fits are computed by the importer (procedures/fits.py).
// Params: $alias, $skill
MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(:Skill {id: $skill})
MATCH (m)-[:BASED_ON]->(e:Entry {correct_given_prior: false})
WITH collect(DISTINCT e) AS wrong
UNWIND wrong AS e
OPTIONAL MATCH (e)-[:SHOWS]->(:ErrorType)-[:MATCHES]->(m1:Misconception)
OPTIONAL MATCH (e)-[:FITS]->(m2:Misconception)
WITH wrong, collect(DISTINCT m1) + collect(DISTINCT m2) AS candidates
UNWIND candidates AS mc
WITH DISTINCT wrong, mc
WITH mc, size(wrong) AS wrong_entries,
     [x IN wrong WHERE (x)-[:FITS]->(mc) | x.id] AS fitting,
     size([x IN wrong WHERE (x)-[:SHOWS]->(:ErrorType)-[:MATCHES]->(mc)]) AS matched_entries,
     [(t:ErrorType)-[x:MATCHES]->(mc) | t.id + ' ' + x.strength] AS matches
RETURN mc.description AS misconception, size(fitting) AS fitting_entries, matched_entries, wrong_entries,
       fitting, matches, mc.source AS source, mc.publisher_id AS publisher_id
ORDER BY fitting_entries DESC, matched_entries DESC, misconception
