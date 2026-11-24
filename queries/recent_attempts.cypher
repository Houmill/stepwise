// recent_attempts: Final answers only (the baseline agent's whole view).
// The last $limit attempts, newest first: procedure, operands, final answer right or wrong.
// No steps, entries, errors or skills.
// Params: $alias, $limit
MATCH (:Student {alias: $alias})-[:MADE]->(a:Attempt)-[:ON]->(p:Problem)
RETURN a.started_at AS at, p.procedure AS procedure, p.operands AS operands, a.final_correct AS final_correct
ORDER BY at DESC
LIMIT $limit
