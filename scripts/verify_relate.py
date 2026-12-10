"""Evidence for the five VERIFY items in BUILD_BRIEF section 6 (see docs/RELATE_NOTES.md).

Runs in a temporary directory; touches no repository store.
    python scripts/verify_relate.py
"""

import os
import platform
import shutil
import sys
import tempfile

import relate


UNEXPECTED = []


def run(c, q, p=None, must_fail=False):
    try:
        r = c.execute(q, p or {}).fetchall()
        print("OK  ", " ".join(q.split())[:88], "->", [r_.data() for r_ in r][:3])
        if must_fail:
            UNEXPECTED.append(q)
    except Exception as e:  # report, keep going
        print("FAIL", " ".join(q.split())[:88], "->", type(e).__name__, str(e)[:160])
        if not must_fail:
            UNEXPECTED.append(q)


def main():
    print(f"relate {relate.__version__ if hasattr(relate, '__version__') else '?'} on "
          f"{platform.system()} {platform.machine()}, Python {sys.version.split()[0]}")
    d = tempfile.mkdtemp()
    path = os.path.join(d, "v.rl")

    print("\n[1] Python API: open by path, parameters, transactions, close")
    c = relate.connect(path)
    run(c, "CREATE (:Skill {id: $id})", {"id": "a"})
    c.autocommit = False
    c.execute("CREATE (:Tmp {id: 1})")
    c.rollback()
    c.execute("CREATE (:Skill {id: 'b'})")
    c.commit()
    c.autocommit = True
    run(c, "MATCH (t:Tmp) RETURN count(t) AS rolled_back_left")
    run(c, "MATCH (s:Skill) RETURN collect(s.id) AS committed")
    c.close()

    print("\n[2] Cypher dialect")
    c = relate.connect(path)
    run(c, "CREATE CONSTRAINT skill_id IF NOT EXISTS FOR (s:Skill) REQUIRE s.id IS UNIQUE")
    run(c, "CREATE (:Skill {id: 'a'})", must_fail=True)  # uniqueness
    run(c, "UNWIND $rows AS r MERGE (s:Skill {id: r}) RETURN count(s) AS n", {"rows": ["a", "b", "c", "d"]})
    run(c, "UNWIND [['a','b'],['b','c'],['a','d']] AS e MATCH (x:Skill {id: e[0]}), (y:Skill {id: e[1]}) "
           "MERGE (x)-[:REQUIRES]->(y)")
    run(c, "MATCH p = (:Skill {id: 'a'})-[:REQUIRES*1..8]->(x) RETURN x.id AS id, [n IN nodes(p) | n.id] AS path "
           "ORDER BY length(p) DESC")
    run(c, "MATCH (x:Skill) WHERE NOT EXISTS { MATCH (x)-[:REQUIRES]->() } RETURN collect(x.id) AS leaves")
    run(c, "MATCH (x:Skill) RETURN x.id AS id, COUNT { (x)-[:REQUIRES]->() } AS n ORDER BY id")
    run(c, "MATCH p = shortestPath((:Skill {id: 'a'})-[:REQUIRES*1..8]->(:Skill {id: 'c'})) RETURN length(p) AS l")
    run(c, "MATCH p = SHORTEST 1 (:Skill {id: 'a'})-[:REQUIRES]->+(:Skill {id: 'c'}) RETURN length(p) AS l")
    run(c, "MATCH (x:Skill {id: 'a'}) RETURN [(x)-[:REQUIRES]->(y) | y.id] AS direct")
    run(c, "MATCH (x:Skill) WITH x ORDER BY x.id CALL (x) { MATCH (x)-[:REQUIRES]->(y) RETURN count(y) AS k } "
           "RETURN x.id AS id, k")
    c.close()

    print("\n[1b] locking: one handle per store")
    w = relate.connect(path)
    for ro in (True, False):
        try:
            relate.connect(path, read_only=ro)
            print(f"second open (read_only={ro}) succeeded")
        except Exception as e:
            print(f"second open (read_only={ro}) refused:", type(e).__name__, str(e)[:100])
    w.close()
    r = relate.connect(path, read_only=True)
    run(r, "CREATE (:X)", must_fail=True)  # read-only
    r.close()

    print("\n[4] copy: a closed .rl file copied byte for byte opens as the same store")
    copy = os.path.join(d, "copy.rl")
    shutil.copyfile(path, copy)
    c2 = relate.connect(copy, read_only=True)
    run(c2, "MATCH ()-[r:REQUIRES]->() RETURN count(r) AS rels")
    c2.close()
    print("files:", sorted(os.listdir(d)))
    shutil.rmtree(d)
    if UNEXPECTED:
        print(f"\n{len(UNEXPECTED)} unexpected result(s): {UNEXPECTED}")
        return 1
    print("\nALL AS EXPECTED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
