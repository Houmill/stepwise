# Relate notes

Findings about Relate 1.2.0 (`relate-db==1.2.0`, `@relate/relate-wasm@1.2.0`), so nothing is rediscovered twice.
Read at the start of each session. Reproduce the Python evidence with `python scripts/verify_relate.py`
(runs in a temp directory, prints every statement with OK/FAIL).

## VERIFY answers (docs/BUILD_BRIEF.md section 6)

### 1. Python API — confirmed

```python
import relate
conn = relate.connect("student.rl")                 # creates the single-file store if missing
conn = relate.connect("student.rl", read_only=True) # every write refused
conn.execute("MATCH (s:Skill {id: $id}) RETURN s.name AS name", {"id": "sub_regroup"}).fetchall()
row.data()            # -> dict;  cursor.single() -> one row
conn.autocommit = False; ...; conn.commit()  # or conn.rollback()
conn.close()
relate.connect(":memory:")                     # in-memory store (eval, agent runs)
```

Evidence (`scripts/verify_relate.py`, macOS arm64, Python 3.11):
```
OK   MATCH (t:Tmp) RETURN count(t) AS rolled_back_left -> [{'rolled_back_left': 0}]
OK   MATCH (s:Skill) RETURN collect(s.id) AS committed -> [{'committed': ['a', 'b']}]
```
Wrapped in `src/stepwise/graph/store.py` (`open_store`, `transaction`).

### 2. Cypher dialect — everything we need works

All OK in `scripts/verify_relate.py`: `CREATE CONSTRAINT ... IF NOT EXISTS ... REQUIRE n.id IS UNIQUE`
(violations raise `IntegrityError ... ConstraintValidationFailed`), `MERGE`, `UNWIND $rows`, bounded
variable-length paths `*0..8` / `*1..8` with `nodes(p)`, `EXISTS { MATCH ... }` and `NOT EXISTS { ... }`,
`COUNT { ... }`, `shortestPath(...)`, GQL `SHORTEST 1 ... ->+`, pattern comprehensions (also nested in list
comprehensions), `CALL (x) { ... }` subqueries, `reduce`, `coalesce`, `head`, `collect` of maps,
`labels(n)`, `properties(n)`, `type(r)`. No APOC needed or used.

### 3. Browser store export as `.rl` — NOT possible; fallback used

`@relate/relate-wasm` opens only `:memory:` or `opfs://<name>` (dedicated worker). An OPFS store is laid out as
`relate/<name>/catalog` plus `slot-00` … `slot-63` in the origin's private file system
(reference/api/wasm, "OPFS stores"); there is no export to a `.rl` file and no API to read the raw bytes as one.
Per docs/BUILD_BRIEF.md section 12 the browser therefore keeps its live graph **in memory** and downloads the session
as JSONL events; `python -m stepwise import-session session.jsonl --store work.rl` builds the student store.
Architecture unchanged (the brief's planned fallback).

### 4. Copying a store — byte copy of a closed file

A closed `.rl` file copied with `shutil.copyfile` opens as the same store (evidence:
`OK MATCH ()-[r:REQUIRES]->() RETURN count(r) AS rels -> [{'rels': 3}]` on the copy). Tests copy committed
stores to `tmp_path` this way (`tests/conftest.py::store_copy`). `relate clone SOURCE DEST` (CLI) is the
documented safe copy of an *open* store (opens the source read-only, never writes it); the CLI is not required
by anything in this repository.

### 5. Store files across macOS, Linux, Windows

`relate-db` 1.2.0 ships wheels for all three. CI (`.github/workflows/ci.yml`) opens the committed `stores/*.rl`
(built on macOS) read-only on Linux, macOS and Windows in `tests/test_synth.py`,
`tests/test_report.py`, `tests/test_agent.py`. **Confirmed**: CI run 45361530999 (2026-11-24) passed on
ubuntu-latest, macos-latest and windows-latest, including the quick start `diagnose` on the committed store.

### 6. The `relate` CLI and MCP server agree with the Python library — confirmed

CLI v1.2.0 installed 2026-11-24 with the install page's `install.sh` (downloaded and read first; it verified the
release signature and SHA-256: `Good "relate-release" signature ... relate-darwin-arm64: OK`). Evidence:
`python scripts/verify_relate_cli.py` (every check on its own temp copy, `DO_NOT_TRACK=1`):
- all three committed stores: node/relationship/label/type counts and every named query (root cause, mastery
  summary, error patterns, recent attempts/evidence, skill timeline, proposal audit, attempt replay, class
  queries) return **identical rows** from `relate --database X --read-only --json` and from `relate-db`;
- `--read-only` refuses a write (`WriteOnReadOnlyAccessDatabase`);
- a node written by the CLI is read back by Python;
- `relate serve --mcp stdio --database class.rl --read-only` (server `relate-mcp 1.2.0`, MCP protocol
  2025-06-18) exposes `read_cypher` (parameters supported) and `get_schema`; every named query through
  `read_cypher` gives the Python rows; a `CREATE` is refused.
Result: `ALL OK`, 85 checks.

## Surprises and working patterns

| What | Message | Fix |
|---|---|---|
| A second handle on the same file, even read-only, even in the same process | `OperationalError: storage locked: <path>` | One handle per store; tests use their own copy. The `diagnose` CLI opens read-only and closes before exit. |
| A read-only handle also blocks a writer | same | Never keep a reader open while building a store. |
| Write on a read-only handle | `WriteOnReadOnlyAccessDatabase: ... read-only mode on this Neo4j instance` | Expected; the message mentions Neo4j. |
| `RETURN a.id AS a ORDER BY a.started_at` | `DataError: property access requires a map, node, relationship ...` | The alias `a` shadows the node in `ORDER BY`; use a different alias. |
| Batched loads | ~1 ms per `UNWIND $rows` statement for our sizes | Use `UNWIND` batches; one transaction per attempt. |
| Properties | lists of ints/strings, `null`, bools round-trip | Structured values (`Proposal.constraints`) are stored as JSON strings. |
| `NOT EXISTS { MATCH ... WHERE ... }` nested twice | works | used in `queries/root_cause.cypher` |
| `relate.connect(Path(...))` | `TypeError: argument 'path': 'PosixPath' object cannot be converted to 'PyString'` | Pass `str(path)`. |
| CLI telemetry | `relate telemetry status` → `enabled (default)` | Set `DO_NOT_TRACK=1` (or `RELATE_TELEMETRY=off`) per process; `relate telemetry off` persists it. |
| MCP `read_cypher` result | one text block holding the JSON envelope (`columns`, `rows`, `plan`, timings, `error`) | Parse the text as JSON. |
| MCP `read_cypher` with a write | `Only MATCH queries are allowed for read-query` (`isError: true`) | Expected on `--read-only`; all named queries pass (ten at the time; twelve since the curriculum links, still identical rows). |
| `relate info --database X.rl` | prints counts at the last checkpoint without opening the store | Quick look at a store. |
| `MATCH (e:Entry) WHERE NOT EXISTS { MATCH (:Mastery)-[:BASED_ON]->(e) } DETACH DELETE e` after a hand-made summary marked a version with no `BASED_ON` as current (2026-12-10, test only) | `PanicException: update counters are non-negative: TryFromIntError(())` (a Rust panic, not a Cypher error) | Not reached by real summaries; the test uses real half/full sessions instead. Not minimised further. |
| WASM `RelateDb.open('opfs://x')` outside a worker | `storage error: OPFS needs a dedicated worker` | The web tool uses `new RelateDb()` (`:memory:`) on the main thread. |

## Not used, on purpose

Full-text search, vector search, `CALL ... IN TRANSACTIONS` (all loads are far below 100,000 rows).
