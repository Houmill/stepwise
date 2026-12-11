// class_blockers: What is blocking the class? (teacher store)
// Sub-skills ordered by how many students are currently `struggling` with them,
// with those students' aliases.
// Params: none
MATCH (st:Student)-[:HAS]->(:Mastery {current: true, status: 'struggling'})-[:OF]->(k:Skill)
WHERE coalesce(k.whole_procedure, false) = false
WITH k, st ORDER BY st.alias               // collect in alias order, the same on every Relate version
WITH k, collect(st.alias) AS students
RETURN k.id AS skill, k.name AS name, size(students) AS struggling, students
ORDER BY struggling DESC, skill
