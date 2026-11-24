// proposal_audit: What did the agent propose, and what happened?
// Every agent proposal, accepted or rejected, oldest first, with the skill it
// targeted, the validator's verdict and the attempt it led to.
// Params: $alias
MATCH (p:Proposal {student: $alias})
OPTIONAL MATCH (p)-[:FOR]->(k:Skill)
OPTIONAL MATCH (p)-[:LED_TO]->(a:Attempt)-[:ON]->(pr:Problem)
RETURN p.id AS proposal, p.at AS at, p.agent AS agent, p.procedure AS procedure, p.constraints AS constraints,
       k.id AS target_skill, p.rationale AS rationale, p.accepted AS accepted, p.reject_reason AS reject_reason,
       a.id AS attempt, pr.id AS problem, a.final_correct AS final_correct
ORDER BY at, proposal
