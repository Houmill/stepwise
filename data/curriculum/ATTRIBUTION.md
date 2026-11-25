# Attribution: curriculum data

`slice.jsonl` is a **filtered and reduced** slice of the **Learning Commons Knowledge Graph**, full export v1.17.0
(https://cdn.learningcommons.org/knowledge-graph/v1.17.0/exports/nodes.jsonl and relationships.jsonl), retrieved
and filtered on 2026-11-24 by `python -m stepwise build-curriculum`. The full export contains only Open datasets
(Learning Commons: "These files don't include gated datasets").

**Changes made:** rows were filtered (below) and each row keeps only some fields (for example a standard keeps
its code, description, grade, jurisdiction, author and licence; a lesson keeps only its course, grade, name and
position by unit and section, no lesson content). Nothing was reworded. Each row keeps its own `license` field.

Each source keeps its own licence; the slice is not under one licence. Licence links:
CC BY 4.0 = https://creativecommons.org/licenses/by/4.0/, CC0 = https://creativecommons.org/publicdomain/zero/1.0/.

| Rows kept | Source (dataset, provider) | Licence | Credit |
|---|---|---|---|
| 52 standards: 15 core Common Core mathematics standards and their direct `buildsTowards` neighbours | U.S. academic standards (Open), Common Core State Standards for Mathematics, provided by Common Good Learning Tools | CC BY 4.0 (row-level `license` on all 52 rows) | "Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Common Core Mathematics standards provided by Common Good Learning Tools available at https://corestandards.org/wp-content/uploads/2023/09/Math_Standards1.pdf." (identical on all 52 rows) |
| 91 `buildsTowards` relationships among those standards | Math Coherence Map (Open), Student Achievement Partners | CC0 from Student Achievement Partners (the rows carry Learning Commons' CC BY 4.0) | Courtesy credit: "Learning progressions are provided under CC0 from Student Achievement Partners." |
| 59 learning components supporting the 15 core standards | Math learning components (Open), Achievement Network | CC BY 4.0 | "Math learning components are provided under CC BY 4.0 from Achievement Network." |
| 258 lesson rows (246 lessons) aligned as addressing the 15 core standards | Illustrative Mathematics 360, **scope and sequence only** (the Open part; the Gated instructional and assessment materials are not used) | CC BY 4.0 | "Scope and sequence of the Illustrative Mathematics 360 curriculum are provided under CC BY 4.0 from Illustrative Mathematics." |
| 29 misconceptions that this project matched by hand to its error patterns | Eedi Misconceptions Graph v1.0 (Open), Eedi Ltd. | CC BY 4.0 | "Eedi Misconceptions Graph v1.0 (c) 2026 Eedi Ltd. is licensed under CC BY 4.0 and available at https://www.eedi.com." (dataset page: "Copyright © 2026 Eedi Ltd. Licensed under CC BY 4.0.") |

The credit lines are Learning Commons' wording from its licence page
(https://docs.learningcommons.org/knowledge-graph/resources/license.md), except the standards line, which is the
row-level statement. The attribution statements on the source rows of the export, quoted unchanged (the slice keeps
each row's `license`, not its statement):

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Common Core Mathematics standards provided by Common Good Learning Tools available at https://corestandards.org/wp-content/uploads/2023/09/Math_Standards1.pdf.

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Learning Commons received learning progressions under CC0 from Student Achievement Partners.

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Learning Commons received learning components under CC BY-4.0 from Achievement Network.

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Learning Commons received the scope and sequence of the Illustrative Mathematics 360 curriculum under CC BY-4.0 from Illustrative Mathematics.

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license, available at https://creativecommons.org/licenses/by/4.0. "Eedi Misconceptions Graph v1.0" (c) 2026 Eedi Ltd., licensed under CC BY 4.0 and available at https://www.eedi.com.

**Not from Learning Commons:** the sub-skills, their `REQUIRES` edges, error types, bug models, the misconception
matches, lesson hints, coverage levels and all student data are authored or synthetic for this project and are
under the repository's own licence.

**No endorsement.** Naming Learning Commons, Common Good Learning Tools, Student Achievement Partners, Achievement
Network, Illustrative Mathematics and Eedi credits the sources; none of them endorses this project, and no logo is
used. Learning Commons' Knowledge Graph terms say its resources are not intended for high-stakes educational
decisions such as formal student evaluation, placement or grading; neither is Stepwise.

Terms read on 2026-11-25: https://docs.learningcommons.org/knowledge-graph/resources/license.md,
https://docs.learningcommons.org/knowledge-graph/resources/terms-of-use.md and
https://learningcommons.org/terms-of-use/ (last updated 22 September 2026).
