// lessons_for: Where is this skill taught?
// Lessons of the Illustrative Mathematics 360 curriculum (via Learning Commons, CC BY 4.0) aligned as
// addressing the standard the skill is PART_OF (or the skill itself, if it is a standard). Lessons whose
// "section: name" matches the skill's authored lesson_hint come first, then curriculum order.
// Params: $skill, $limit
MATCH (k:Skill {id: $skill})
OPTIONAL MATCH (k)-[:PART_OF]->(p:Skill)
WITH k, coalesce(p, k) AS std
MATCH (l:Lesson)-[:TEACHES]->(std)
WITH std, l, coalesce((coalesce(l.section, '') + ': ' + l.name) =~ k.lesson_hint, false) AS on_topic
RETURN std.code AS standard, l.course AS course, l.unit_number AS unit_number, l.unit AS unit,
       l.section_letter AS section_letter, l.section AS section, l.lesson AS lesson, l.name AS name, on_topic
ORDER BY on_topic DESC, course, l.order, l.id
LIMIT $limit
