# Attribution: curriculum data

`slice.jsonl` is a filtered slice of the **Learning Commons Knowledge Graph**.

- Source: Learning Commons Knowledge Graph full export, v1.17.0 (https://cdn.learningcommons.org/knowledge-graph/v1.17.0/exports/nodes.jsonl and relationships.jsonl)
- Retrieved and filtered: 2026-11-24 by `python -m stepwise build-curriculum`
- Licence: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The learning progressions (`buildsTowards`) were received by Learning Commons under CC0 from Student Achievement Partners.
- Kept: 52 multi-state Common Core mathematics standards (15 core, the rest their direct `buildsTowards` neighbours) and 91 `buildsTowards` relationships among them.
- Not from Learning Commons: the sub-skills, their REQUIRES edges, error types and all student data, which are authored or synthetic for this project.

Attribution statements carried in the data:

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Common Core Mathematics standards provided by Common Good Learning Tools available at https://corestandards.org/wp-content/uploads/2023/09/Math_Standards1.pdf.

> Knowledge Graph is provided by Learning Commons under the CC BY-4.0 license. Learning Commons received learning progressions under CC0 from Student Achievement Partners.
