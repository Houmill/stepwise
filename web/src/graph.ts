// Live, in-memory Relate graph of the current session (the browser cannot export an
// OPFS store as .rl, see docs/RELATE_NOTES.md; the session JSONL is the persistent path).
import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { JudgedEntry, Problem, Step } from "./engine";

export interface Envelope {
  columns: string[];
  rows: Record<string, any>[];
  error: string | null;
}

let db: RelateDb | null = null;

export async function openGraph(): Promise<void> {
  await init({ module_or_path: wasmUrl });
  db = new RelateDb();
}

export function run(query: string, params: Record<string, unknown> = {}): Envelope {
  if (!db) throw new Error("graph not open");
  const env = JSON.parse(db.execute(query, JSON.stringify(params))) as Envelope;
  if (env.error) throw new Error(`${env.error}\n${query}`);
  return env;
}

/** Write (MERGE) one attempt as the student store would hold it. Idempotent. */
export function writeAttempt(alias: string, attemptId: string, p: Problem, steps: Step[], judged: JudgedEntry[]): void {
  run("MERGE (s:Student {alias: $alias}) MERGE (a:Attempt {id: $aid}) SET a.procedure = $proc "
    + "MERGE (s)-[:MADE]->(a)", { alias, aid: attemptId, proc: p.procedure });
  run("MATCH (a:Attempt {id: $aid}) UNWIND $steps AS st "
    + "MERGE (s:Step {id: st.id}) SET s.index = st.index, s.kind = st.kind, s.expected_abs = st.expected "
    + "MERGE (k:Skill {id: st.skill}) MERGE (a)-[:HAS_STEP]->(s) MERGE (s)-[:EXERCISES]->(k)",
  { aid: attemptId, steps: steps.map((s) => ({ id: `${attemptId}:s${s.index}`, index: s.index, kind: s.kind, skill: s.skill, expected: s.expected })) });
  const rows = judged.map((e, n) => ({
    id: e.entry_id, step: `${attemptId}:s${e.step_index}`, value: e.value, at: e.at, first: e.is_first,
    ok: e.correct_given_prior, error: e.error_type, prev: prevOf(judged, n),
  }));
  run("UNWIND $rows AS r MATCH (s:Step {id: r.step}) MERGE (e:Entry {id: r.id}) "
    + "SET e.value = r.value, e.at = r.at, e.is_first = r.first, e.correct_given_prior = r.ok "
    + "MERGE (s)-[:HAS_ENTRY]->(e)", { rows });
  run("UNWIND $rows AS r WITH r WHERE r.error IS NOT NULL MATCH (e:Entry {id: r.id}) "
    + "MERGE (t:ErrorType {id: r.error}) MERGE (e)-[:SHOWS]->(t)", { rows });
  run("UNWIND $rows AS r WITH r WHERE r.prev IS NOT NULL MATCH (p:Entry {id: r.prev}), (e:Entry {id: r.id}) "
    + "MERGE (p)-[:REPLACED_BY]->(e)", { rows });
}

function prevOf(judged: JudgedEntry[], n: number): string | null {
  for (let k = n - 1; k >= 0; k--) if (judged[k].step_index === judged[n].step_index) return judged[k].entry_id;
  return null;
}

export interface AttemptGraph {
  steps: { id: string; index: number; kind: string; skill: string }[];
  entries: { id: string; step: string; value: string; ok: boolean | null; error: string | null; replacedBy: string | null }[];
  counts: { nodes: number; relationships: number };
}

/** Read back the current attempt from the graph (what the panel draws). */
export function readAttempt(attemptId: string): AttemptGraph {
  const steps = run("MATCH (:Attempt {id: $aid})-[:HAS_STEP]->(s:Step)-[:EXERCISES]->(k:Skill) "
    + "RETURN s.id AS id, s.index AS index, s.kind AS kind, k.id AS skill ORDER BY index", { aid: attemptId }).rows as AttemptGraph["steps"];
  const entries = run("MATCH (:Attempt {id: $aid})-[:HAS_STEP]->(s:Step)-[:HAS_ENTRY]->(e:Entry) "
    + "OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType) OPTIONAL MATCH (e)-[:REPLACED_BY]->(n:Entry) "
    + "RETURN e.id AS id, s.id AS step, e.value AS value, e.correct_given_prior AS ok, t.id AS error, n.id AS replacedBy "
    + "ORDER BY e.at, id", { aid: attemptId }).rows as AttemptGraph["entries"];
  const nodes = run("MATCH (n) RETURN count(n) AS n").rows[0].n;
  const relationships = run("MATCH ()-[r]->() RETURN count(r) AS n").rows[0].n;
  return { steps, entries, counts: { nodes, relationships } };
}
