"""Cross-check the committed stores with the Relate CLI (optional; needs `relate` on PATH).

For every committed store and every named query, the result from the Python library (`relate-db`) is compared
with the result from the `relate` CLI, each on its own temp copy (a store is locked by whichever process opens
it). Then the other direction: the CLI writes to a copy and Python reads the write back. Last, the MCP server
(`relate serve --mcp stdio --read-only`) on a copy of the class store: every named query through its
`read_cypher` tool gives the Python rows, `get_schema` lists our labels, and a write is refused. Also the README's
"Explore it yourself" commands, run exactly as written in bash on a fresh copy, must each print what they promise.

    python scripts/verify_relate_cli.py            # prints OK/FAIL per check, exit 1 on any FAIL

Telemetry: every CLI call runs with DO_NOT_TRACK=1.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stepwise.graph.store import load_query, open_store, rows  # noqa: E402

RELATE = shutil.which("relate") or str(Path.home() / ".local" / "bin" / "relate")
ENV = {**os.environ, "DO_NOT_TRACK": "1"}
FAILS: list[str] = []


def cli(store: Path, query: str, params: dict | None = None, read_only: bool = True) -> list[dict]:
    args = [RELATE, "--database", str(store), "--json"]
    if read_only:
        args.append("--read-only")
    for k, v in (params or {}).items():
        args += ["--param", f"{k}={json.dumps(v)}"]
    out = subprocess.run(args + [query], capture_output=True, text=True, env=ENV, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or out.stdout.strip())
    return json.loads(out.stdout)["data"]


def norm(x):
    if isinstance(x, float):
        return round(x, 9)
    if isinstance(x, dict):
        return {k: norm(v) for k, v in sorted(x.items())}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'OK  ' if ok else 'FAIL'} {label}{('  ' + detail) if detail else ''}")
    if not ok:
        FAILS.append(label)


def compare(label: str, py: list[dict], cl: list[dict]) -> None:
    a, b = norm(py), norm(cl)
    if a == b:
        check(label, True, f"{len(a)} rows identical")
    elif sorted(map(json.dumps, a)) == sorted(map(json.dumps, b)):
        check(label, True, f"{len(a)} rows identical as a set (order not fixed by the query)")
    else:
        check(label, False, f"python {json.dumps(a)[:300]} | cli {json.dumps(b)[:300]}")


COUNTS = {
    "nodes": "MATCH (n) RETURN count(n) AS n",
    "relationships": "MATCH ()-[r]->() RETURN count(r) AS n",
    "labels": "MATCH (n) UNWIND labels(n) AS l RETURN l AS label, count(*) AS n ORDER BY label",
    "rel types": "MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n ORDER BY t",
}


def query_plan(py_conn, store_name: str) -> list[tuple[str, str, dict]]:
    """(label, cypher, params) for every check on one store; params come from the store itself."""
    plan = [(f"count {k}", q, {}) for k, q in COUNTS.items()]
    aliases = [r["a"] for r in rows(py_conn, "MATCH (s:Student) RETURN s.alias AS a ORDER BY a")]
    if store_name == "class.rl":
        plan += [(f"query {q}", load_query(q), {}) for q in ("who_needs_help", "class_blockers")]
        aliases = aliases[:3]
    for a in aliases:
        att = rows(py_conn, "MATCH (:Student {alias: $a})-[:MADE]->(x:Attempt) RETURN x.id AS id "
                            "ORDER BY x.started_at LIMIT 1", {"a": a})
        p = {"alias": a, "limit": 10, "skill": "sub_regroup", "min_attempts": 1}
        for q, params in [("root_cause", {"alias": a}), ("mastery_summary", {"alias": a}),
                          ("error_patterns", {"alias": a, "min_attempts": 1}),
                          ("recent_attempts", {"alias": a, "limit": 10}),
                          ("recent_evidence", {k: p[k] for k in ("alias", "limit", "skill")}),
                          ("skill_timeline", {"alias": a, "skill": "sub_regroup"}),
                          ("proposal_audit", {"alias": a}),
                          ("known_misconceptions", {"alias": a, "skill": "sub_regroup"}),
                          ("lessons_for", {"skill": "sub_regroup", "limit": 3})]:
            plan.append((f"query {q} ({a})", load_query(q), params))
        if att and store_name != "class.rl":  # the teacher store holds no attempts
            plan.append((f"query attempt_replay ({att[0]['id']})", load_query("attempt_replay"), {"attempt": att[0]["id"]}))
    return plan


class Mcp:
    """Minimal MCP stdio client: newline-delimited JSON-RPC, as `relate serve --mcp stdio` speaks it."""

    def __init__(self, store: Path):
        self.p = subprocess.Popen([RELATE, "serve", "--mcp", "stdio", "--database", str(store), "--read-only"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=ENV)
        self.n = 0
        self.info = self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                "clientInfo": {"name": "stepwise-verify", "version": "0"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, msg: dict) -> None:
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def request(self, method: str, params: dict) -> dict:
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("MCP server closed: " + self.p.stderr.read())
            msg = json.loads(line)
            if msg.get("id") == self.n:
                return msg["result"]

    def call(self, tool: str, args: dict) -> tuple[bool, str]:
        r = self.request("tools/call", {"name": tool, "arguments": args})
        return (not r.get("isError", False)), "".join(c.get("text", "") for c in r["content"])

    def cypher(self, statement: str, params: dict) -> list[dict]:
        ok, text = self.call("read_cypher", {"statement": statement, "parameters": params})
        if not ok:
            raise RuntimeError(text)
        env = json.loads(text)
        if env.get("error"):
            raise RuntimeError(env["error"])
        return [r if isinstance(r, dict) else dict(zip(env["columns"], r)) for r in env["rows"]]

    def close(self) -> None:
        self.p.stdin.close()
        self.p.wait(10)


def check_mcp(tmp: Path) -> None:
    print("== MCP server (stdio, read-only) on class.rl")
    py_copy, mcp_copy = tmp / "mcp-py-class.rl", tmp / "mcp-class.rl"
    shutil.copyfile(ROOT / "stores" / "class.rl", py_copy)
    shutil.copyfile(ROOT / "stores" / "class.rl", mcp_copy)
    with open_store(str(py_copy), read_only=True) as c:
        plan = query_plan(c, "class.rl")
        py_results = [rows(c, q, params) for _, q, params in plan]
    m = Mcp(mcp_copy)
    try:
        info = m.info.get("serverInfo", {})
        tools = [t["name"] for t in m.request("tools/list", {})["tools"]]
        check("MCP handshake and tools", "read_cypher" in tools and "get_schema" in tools,
              f"{info.get('name')} {info.get('version')}, tools {tools}")
        for (label, q, params), py in zip(plan, py_results):
            try:
                compare(f"mcp {label}", py, m.cypher(q, params))
            except Exception as e:  # noqa: BLE001
                check(f"mcp {label}", False, f"mcp error: {str(e)[:200]}")
        ok, text = m.call("get_schema", {})
        labels = set(json.loads(text)) if ok else set()
        want = {"Student", "Skill", "Mastery", "Entry", "ErrorType"}
        check("mcp get_schema lists the teacher-store labels", want <= labels, ", ".join(sorted(labels)))
        ok, text = m.call("read_cypher", {"statement": "CREATE (:Probe {x: 1})"})
        check("mcp refuses a write", not ok, text[:100])
    finally:
        m.close()
    print()


EXPLORE_EXPECT = [  # (what the README comment promises, text every run must print)
    ("root-cause paths", ["sub_regroup", "long_division", "Subtraction with regrouping"]),
    ("one attempt, with corrections", ["E_SUB_BASIC", "replaced_by", "bring_down"]),
    ("judgement history", ["struggling", "supersedes", "version"]),
]


def check_readme_explore(tmp: Path) -> None:
    """Run the README's Explore-it-yourself block line by line, as a reader would paste it."""
    import re
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("### Explore it yourself", 1)[1]
    block = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
    work = tmp / "explore"
    work.mkdir()
    shutil.copytree(ROOT / "stores", work / "stores")
    shutil.copytree(ROOT / "queries", work / "queries")
    commands, cur = [], ""
    for line in block.splitlines():  # a command continues while its double quotes are unbalanced
        cur = f"{cur}\n{line}" if cur else line
        if cur.count('"') % 2 == 0:
            commands.append(cur)
            cur = ""
    env = {**ENV, "PATH": f"{Path(RELATE).parent}{os.pathsep}{ENV.get('PATH', '')}"}
    runs = [subprocess.run(["bash", "-c", c], cwd=work, capture_output=True, text=True, env=env, timeout=120)
            for c in commands]
    check("README explore: the copy command runs", runs[0].returncode == 0, runs[0].stderr.strip()[:100])
    for (label, needles), r in zip(EXPLORE_EXPECT, runs[1:]):
        missing = [n for n in needles if n not in r.stdout]
        check(f"README explore: {label}", r.returncode == 0 and not missing,
              f"{len(r.stdout.splitlines())} lines" + (f", missing {missing}" if missing else "") + (f", {r.stderr.strip()[:100]}" if r.returncode else ""))
    check("README explore: four commands", len(commands) == 1 + len(EXPLORE_EXPECT), str(len(commands)))


def main() -> int:
    out = subprocess.run([RELATE, "--version"], capture_output=True, text=True, env=ENV)
    print(f"CLI: {out.stdout.splitlines()[0] if out.returncode == 0 else 'NOT FOUND at ' + RELATE}")
    if out.returncode != 0:
        return 1
    import relate
    print(f"Python: relate-db {getattr(relate, '__version__', '?')}\n")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for store in sorted((ROOT / "stores").glob("*.rl")):
            print(f"== {store.name}")
            py_copy, cli_copy = tmp / f"py-{store.name}", tmp / f"cli-{store.name}"
            shutil.copyfile(store, py_copy)
            shutil.copyfile(store, cli_copy)
            with open_store(str(py_copy), read_only=True) as c:
                plan = query_plan(c, store.name)
                py_results = [rows(c, q, params) for _, q, params in plan]
            for (label, q, params), py in zip(plan, py_results):
                try:
                    compare(label, py, cli(cli_copy, q, params))
                except Exception as e:  # noqa: BLE001
                    check(label, False, f"cli error: {e}")
            try:
                cli(cli_copy, "CREATE (:Probe {x: 1})")
                check("read-only CLI refuses a write", False, "write was accepted")
            except RuntimeError as e:
                check("read-only CLI refuses a write", True, str(e).splitlines()[0][:100])
            print()

        print("== CLI writes, Python reads")
        w = tmp / "cli-write.rl"
        shutil.copyfile(ROOT / "stores" / "student_thin_data.rl", w)
        cli(w, "MERGE (:Note {id: 'cli-probe', text: 'written by the relate CLI', n: 3})", read_only=False)
        with open_store(str(w), read_only=True) as c:
            got = rows(c, "MATCH (n:Note {id: 'cli-probe'}) RETURN n.text AS text, n.n AS n")
            total = rows(c, "MATCH (n) RETURN count(n) AS n")[0]["n"]
        check("Python reads the CLI's write", got == [{"text": "written by the relate CLI", "n": 3}], f"{got}, {total} nodes")
        print()
        check_mcp(tmp)
        print()
        print("== README: Explore it yourself")
        check_readme_explore(tmp)
    print(f"{'ALL OK' if not FAILS else str(len(FAILS)) + ' FAILED: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
