"""Teacher report: one static HTML page from a class (teacher) store.

In brief: the next steps as practice groups (proposals; the teacher decides). Then (a) who needs
help today and why, (b) what is blocking the class, (c) per student, folded, the root-cause path with
evidence entries and the mastery timeline.
Every judgement on the page links to the evidence entries it is BASED_ON.
Behaviour only: the page describes what was written, never the child.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List, Optional

from ..diagnosis import Diagnosis, curriculum_notes, data_modes, diagnose, judged_at, lesson_label, source_sentence
from ..graph.store import rows, run_query
from ..rules.mastery import load_config, parse_time

STATUS_LABEL = {"mastered": "mastered", "developing": "developing", "struggling": "struggling", "unknown": "not enough evidence"}


def stale_students(conn, stale_days: int) -> Dict[str, str]:
    """Students whose newest practice is more than ``stale_days`` older than the class's newest (rule 4:
    their judgements count as not enough evidence). Measured against the store, never the wall clock."""
    last = {r["alias"]: r["t"] for r in rows(conn, "MATCH (st:Student)-[:HAS]->(m:Mastery {current: true}) "
                                                  "RETURN st.alias AS alias, max(m.as_of) AS t") if r["t"]}
    if not last:
        return {}
    newest = parse_time(max(last.values()))
    return {a: t for a, t in last.items() if (newest - parse_time(t)).total_seconds() / 86400 > stale_days}


def gather(conn) -> Dict[str, Any]:
    stale = stale_students(conn, load_config()["stale_days"])
    helpers = run_query(conn, "who_needs_help")
    diagnoses = {h["alias"]: diagnose(conn, h["alias"]) for h in helpers if h["alias"] not in stale}
    # rules r6: a skill the diagnosis holds back (struggling recently, not overall) is watched, not counted
    held = {a: {c.skill for c in d.recent_only} for a, d in diagnoses.items()}
    for h in helpers:
        h["prerequisites"] = [k for k in h["prerequisites"] if k not in held.get(h["alias"], ())]
        h["struggling_prerequisites"] = len(h["prerequisites"])
    blockers = []
    for b in run_query(conn, "class_blockers"):
        who = [a for a in b["students"] if a not in stale and b["skill"] not in held.get(a, ())]
        if who:
            blockers.append(dict(b, students=who, struggling=len(who)))
    blockers.sort(key=lambda b: (-b["struggling"], b["skill"]))
    students: List[Dict[str, Any]] = []
    for h in helpers:
        alias = h["alias"]
        if alias in stale:
            students.append({"help": h, "stale": stale[alias], "diagnosis": Diagnosis(alias, []), "current": [],
                             "timelines": {}, "notes": {}})
            continue
        d = diagnoses[alias]
        current = rows(conn, """
            MATCH (:Student {alias: $alias})-[:HAS]->(m:Mastery {current: true})-[:OF]->(k:Skill)
            OPTIONAL MATCH (m)-[:BASED_ON]->(e:Entry)
            OPTIONAL MATCH (e)-[:SHOWS]->(t:ErrorType)
            WITH m, k, e, t ORDER BY e.at
            RETURN k.id AS skill, k.name AS name, m.id AS mastery, m.status AS status, m.as_of AS as_of,
                   m.first_entry_accuracy AS accuracy, m.opportunities AS opportunities,
                   m.repeated_error AS repeated_error,
                   collect({entry: e.id, value: e.value, expected: e.expected_given_prior,
                            ok: e.correct_given_prior, step_kind: e.step_kind, error: t.id, at: e.at,
                            procedure: e.procedure}) AS evidence
            ORDER BY skill
        """, {"alias": alias})
        timelines, notes = {}, {}
        for c in d.causes[:2]:
            timelines[c.skill] = run_query(conn, "skill_timeline", {"alias": alias, "skill": c.skill})
            notes[c.skill] = curriculum_notes(conn, alias, c.skill)
        students.append({"help": h, "diagnosis": d, "current": current, "timelines": timelines, "notes": notes})
    lessons = {b["skill"]: [r for r in run_query(conn, "lessons_for", {"skill": b["skill"], "limit": 2}) if r["on_topic"]]
               for b in blockers}
    return {"helpers": helpers, "blockers": blockers, "students": students, "lessons": lessons,
            "modes": data_modes(conn),
            "as_of": rows(conn, "MATCH (m:Mastery {current: true}) RETURN max(m.as_of) AS t")[0]["t"]}


def next_step_groups(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Students grouped by the skill their next step practises (the diagnosis's first cause), largest group first."""
    groups: Dict[str, Dict[str, Any]] = {}
    for s in data["students"]:
        d = s["diagnosis"]
        if s.get("stale") or not d.causes:
            continue
        c = d.causes[0]
        g = groups.setdefault(c.skill, {"skill": c.skill, "name": c.name, "students": [],
                                        "lessons": data.get("lessons", {}).get(c.skill, [])})
        g["students"].append(s["help"]["alias"])
    for g in groups.values():
        g["students"].sort()
    return sorted(groups.values(), key=lambda g: (-len(g["students"]), g["skill"]))


def judgements(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every judgement the page lists, with its evidence ids (used by tests)."""
    out = []
    for s in data["students"]:
        for m in s["current"]:
            ev = [e["entry"] for e in m["evidence"] if e.get("entry")]
            out.append({"student": s["help"]["alias"], "skill": m["skill"], "status": m["status"],
                        "mastery": m["mastery"], "evidence": ev})
    return out


def _e(x: Any) -> str:
    return html.escape("" if x is None else str(x))


def _pct(x) -> str:
    return "–" if x is None else f"{x:.0%}"


def _ev_id(entry_id: str) -> str:
    return "ev-" + "".join(ch if ch.isalnum() else "-" for ch in entry_id)


def status_runs(timeline: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Collapse a skill's versions into runs of one status: a judgement is renewed with each newer practice,
    so "struggling → struggling → struggling" reads as one run with its dates and how often it was renewed."""
    runs: List[List[Dict[str, Any]]] = []
    for t in timeline:
        if runs and runs[-1][-1]["status"] == t["status"]:
            runs[-1].append(t)
        else:
            runs.append([t])
    out = []
    for r in runs:
        first, last = r[0]["as_of"][:10], r[-1]["as_of"][:10]
        n = r[-1]["evidence"]
        text = first if first == last else f"{first} to {last}"
        if len(r) > 1:
            text += f", renewed {len(r) - 1} time{'s' if len(r) > 2 else ''}"
        text += f", latest on {n} entr{'y' if n == 1 else 'ies'}"
        out.append({"status": r[0]["status"], "text": text})
    return out


def _sentence(d: Diagnosis) -> str:
    if d.causes:
        c = d.causes[0]
        wrong = [e for e in c.evidence if e.get("entry")]
        errs = {}
        for e in wrong:
            errs[e["error"]] = errs.get(e["error"], 0) + 1
        common = max(errs.items(), key=lambda kv: kv[1])[0] if errs else None
        n = c.opportunities or 0
        right = None if c.accuracy is None else round(c.accuracy * n)
        miss = "–" if right is None else n - right
        # The judgement is renewed whenever newer practice reaches its window, so "last N" holds up to as_of.
        detail = f"{miss} of the last {n} first attempts on {c.name.lower()} steps were wrong"
        if common:
            detail += f", most often {common}"
        if c.as_of:
            detail += f" (up to {judged_at(c.as_of)})"
        return f"Practise <b>{_e(c.name)}</b>: {detail}."
    if d.recent_only:
        return ("Watch " + ", ".join(_e(c.skill) for c in d.recent_only) + ": recent errors cluster there, "
                "but not across all practice so far, so no gap is named yet.")
    if d.not_enough_evidence:
        return "Not enough evidence yet on " + ", ".join(_e(c.skill) for c in d.not_enough_evidence) + "."
    if d.struggling:
        return "Errors are spread across steps; no single sub-skill stands out."
    return "No skill is struggling."


CSS = """
td.small { font-size: 0.85em; } footer { font-size: 0.85em; color: var(--muted); margin-top: 2em; border-top: 1px solid var(--line); }
:root { color-scheme: light dark; --fg:#1d1d1f; --muted:#6b6b70; --line:#d9d9de; --bg:#fff; --accent:#0b5cad;
  --s-struggling:#b3261e; --s-developing:#8a5a00; --s-mastered:#1e6b35; --s-unknown:#5f6368; }
@media (prefers-color-scheme: dark) { :root { --fg:#ececef; --muted:#a0a0a8; --line:#3a3a40; --bg:#141416; --accent:#7fb2ff;
  --s-struggling:#ff8a80; --s-developing:#f6c26b; --s-mastered:#7fd08f; --s-unknown:#b0b3b8; } }
body { font: 15px/1.5 system-ui, -apple-system, Segoe UI, sans-serif; color: var(--fg); background: var(--bg);
  max-width: 980px; margin: 2rem auto; padding: 0 1rem; }
h1 { font-size: 1.6rem; margin-bottom: .2rem; } h2 { font-size: 1.2rem; margin-top: 2.2rem; border-bottom: 1px solid var(--line); padding-bottom: .3rem; }
h3 { font-size: 1.05rem; margin: 1.6rem 0 .4rem; }
p.note { color: var(--muted); margin-top: 0; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0 1rem; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: .35rem .5rem; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-weight: 600; color: var(--muted); font-size: .85rem; }
a { color: var(--accent); }
.st { font-weight: 600; } .st-struggling { color: var(--s-struggling); } .st-developing { color: var(--s-developing); }
.st-mastered { color: var(--s-mastered); } .st-unknown { color: var(--s-unknown); }
code { font-size: .9em; } .path { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .9em; }
tr:target { outline: 2px solid var(--accent); }
"""


def render(data: Dict[str, Any], title: Optional[str] = None) -> str:
    modes = data.get("modes", [])
    if title is None:
        title = "Class report (synthetic students)" if modes == ["synthetic"] else "Class report"
    out: List[str] = []
    w = out.append
    w("<!doctype html><html lang='en'><head><meta charset='utf-8'>")
    w("<meta name='viewport' content='width=device-width, initial-scale=1'>")
    w(f"<title>{_e(title)}</title><style>{CSS}</style></head><body>")
    w(f"<h1>{_e(title)}</h1>")
    w("<p class='note'>Generated by Stepwise from a class Relate store. Students are listed by pseudonym. "
      "Statements describe what was written on practice steps, never the child. "
      f"{_e(source_sentence(modes, 'The practice data in this store'))} Misconceptions (Eedi Misconceptions Graph v1.0) and lessons "
      "(Illustrative Mathematics 360) come from the Learning Commons Knowledge Graph, CC BY 4.0; the matches to "
      "Stepwise error types are this project's own.</p>")
    if data.get("as_of"):
        w(f"<p class='note'>As of {_e(judged_at(data['as_of']))}, the newest practice in this store. Every judgement "
          "keeps the date of the practice it rests on; nothing is re-dated to the day this page is opened.</p>")
    # In brief: the next steps as practice groups, one per skill a student's next problem targets
    groups = next_step_groups(data)
    active = [s for s in data["students"] if not s.get("stale")]
    w("<h2>Today in brief</h2>")
    w(f"<p>{sum(len(g['students']) for g in groups)} of {len(active)} students have a gap to practise today. "
      "Suggested next step: a short practice group per skill.</p>")
    w("<p class='note'>These are proposals, not decisions. Each student's next problem is proposed from the graph "
      "(by rules, or by an agent whose proposal a validator checks); you see why below and decide what happens in class.</p>")
    w("<table><tr><th>Practise</th><th>Students</th><th>Taught in (Illustrative Mathematics 360)</th></tr>")
    for g in groups:
        who = ", ".join(f"<a href='#st-{_e(a)}'>{_e(a)}</a>" for a in g["students"])
        taught = _e(lesson_label(g["lessons"][0])) if g["lessons"] else "–"
        w(f"<tr><td><b>{_e(g['name'])}</b></td><td>{who}</td><td class='small'>{taught}</td></tr>")
    w("</table><p class='note'>Why each student is in a group, and the evidence, are below.</p>")
    # (a)
    w("<h2>Who needs help today, and why</h2><table><tr><th>Student</th><th>Struggling prerequisites</th><th>Next step</th><th>Evidence</th></tr>")
    for s in data["students"]:
        h, d = s["help"], s["diagnosis"]
        if s.get("stale") or (not h["struggling_prerequisites"] and not d.causes):
            continue
        ev = d.causes[0].evidence[:3] if d.causes else []
        links = " ".join(f"<a href='#{_ev_id(e['entry'])}'>{_e(e['entry'])}</a>" for e in ev)
        w(f"<tr><td><a href='#st-{_e(h['alias'])}'>{_e(h['alias'])}</a></td><td>{h['struggling_prerequisites']}</td>"
          f"<td>{_sentence(d)}</td><td>{links or '–'}</td></tr>")
    w("</table>")
    # (b)
    w("<h2>What is blocking the class</h2><table><tr><th>Sub-skill</th><th>Students struggling</th><th>Who</th>"
      "<th>Taught in (Illustrative Mathematics 360)</th></tr>")
    for b in data["blockers"]:
        who = ", ".join(f"<a href='#st-{_e(a)}'>{_e(a)}</a>" for a in b["students"])
        taught = "<br>".join(_e(lesson_label(r)) for r in data.get("lessons", {}).get(b["skill"], [])) or "–"
        w(f"<tr><td>{_e(b['name'])} <code>{_e(b['skill'])}</code></td><td>{b['struggling']}</td><td>{who}</td>"
          f"<td class='small'>{taught}</td></tr>")
    w("</table>")
    # (c) folded: the openTarget script below opens it when a student or evidence link is followed
    w(f"<details id='per-student'><summary><h2 style='display:inline'>Per student</h2> "
      f"(path, evidence and timeline for {len(data['students'])} students)</summary>")
    for s in data["students"]:
        h, d = s["help"], s["diagnosis"]
        if s.get("stale"):
            w(f"<h3 id='st-{_e(h['alias'])}'>{_e(h['alias'])}</h3><p>Not enough evidence: no practice since "
              f"{_e(judged_at(s['stale']))}, too long before the newest practice in this class to judge today.</p>")
            continue
        w(f"<h3 id='st-{_e(h['alias'])}'>{_e(h['alias'])}</h3><p>{_sentence(d)}</p>")
        for c in d.causes[:2]:
            w(f"<p>Root-cause path: <span class='path'>{' → '.join(_e(p) for p in c.path)}</span> "
              f"(explains struggling {_e(', '.join(c.explains))}).</p>")
            n = s.get("notes", {}).get(c.skill)
            if n:
                for m in n["misconceptions"][:3]:
                    if m["fitting_entries"]:
                        links = " ".join(f"<a href='#{_ev_id(x)}'>{_e(x)}</a>" for x in m["fitting"][:4])
                        how = f"reproduces {m['fitting_entries']} of {m['wrong_entries']} wrong entries exactly ({links})"
                    else:
                        how = f"possible: matches the error type of {m['matched_entries']} of {m['wrong_entries']} wrong entries"
                    w(f"<p class='note'>Misconception (Eedi), {how}: “{_e(m['misconception'])}”</p>")
                if n["lessons"]:
                    w("<p class='note'>Taught in Illustrative Mathematics 360: " + "; ".join(
                        _e(lesson_label(r)) for r in n["lessons"][:3]) + "</p>")
            tl = s["timelines"].get(c.skill, [])
            if tl:
                w("<p class='note'>Timeline of " + _e(c.skill) + ": " + " → ".join(
                    f"<span class='st st-{_e(r['status'])}'>{_e(STATUS_LABEL[r['status']])}</span> ({_e(r['text'])})"
                    for r in status_runs(tl)) + "</p>")
        if d.causes and d.recent_only:
            w("<p class='note'>Watch (recent errors, not across all practice): "
              + ", ".join(_e(c.skill) for c in d.recent_only) + "</p>")
        if d.not_enough_evidence:
            w("<p class='note'>Not enough evidence yet: " + ", ".join(_e(c.skill) for c in d.not_enough_evidence) + "</p>")
        w("<table><tr><th>Skill</th><th>Judgement</th><th>First-entry accuracy</th><th>Based on</th></tr>")
        for m in s["current"]:
            ev = [e for e in m["evidence"] if e.get("entry")]
            wrong = [e for e in ev if e.get("ok") is False]
            links = " ".join(f"<a href='#{_ev_id(e['entry'])}'>✗</a>" for e in wrong[:6])
            w(f"<tr><td>{_e(m['name'])}</td><td><span class='st st-{_e(m['status'])}'>{_e(STATUS_LABEL[m['status']])}</span>"
              f"{' · repeated ' + _e(m['repeated_error']) if m['repeated_error'] else ''}</td>"
              f"<td>{_pct(m['accuracy'])} of {_e(m['opportunities'])}</td>"
              f"<td><a href='#evlist-{_e(h['alias'])}'>{len(ev)} entries</a> {links}</td></tr>")
        w("</table>")
        w(f"<details id='evlist-{_e(h['alias'])}'><summary>Evidence entries for {_e(h['alias'])}</summary><table>"
          "<tr><th>Entry</th><th>Procedure</th><th>Step</th><th>Wrote</th><th>Expected</th><th>Error</th><th>Used by</th></tr>")
        seen: Dict[str, List[str]] = {}
        rowsd: Dict[str, Dict[str, Any]] = {}
        for m in s["current"]:
            for e in m["evidence"]:
                if e.get("entry"):
                    seen.setdefault(e["entry"], []).append(m["mastery"])
                    rowsd[e["entry"]] = e
        for eid in sorted(rowsd, key=lambda k: rowsd[k]["at"] or ""):
            e = rowsd[eid]
            w(f"<tr id='{_ev_id(eid)}'><td><code>{_e(eid)}</code></td><td>{_e(e['procedure'])}</td><td>{_e(e['step_kind'])}</td>"
              f"<td>{_e(e['value'])}</td><td>{_e(e['expected'])}</td><td>{_e(e['error'] or ('–' if e.get('ok') else ''))}</td>"
              f"<td>{_e(', '.join(seen[eid]))}</td></tr>")
        w("</table></details>")
    w("</details>")
    w("<script>function openTarget(){var t=location.hash&&document.getElementById(location.hash.slice(1));"
      "for(var n=t;n;n=n.parentElement){if(n.tagName==='DETAILS'){n.open=true;}}if(t){t.scrollIntoView();}}"
      "addEventListener('hashchange',openTarget);openTarget();</script>")
    from ..headline import HEADLINE
    w(f"<footer class='small'><p>About Stepwise: {_e(HEADLINE)} The evaluation uses synthetic students only; "
      "see the README for its limits.</p>"
      "<p>Curriculum data: a filtered slice of the Learning Commons Knowledge Graph v1.17.0. Common Core State "
      "Standards for Mathematics provided by Common Good Learning Tools; learning components from Achievement "
      "Network; scope and sequence of the Illustrative Mathematics 360 curriculum from Illustrative Mathematics; "
      "\u201cEedi Misconceptions Graph v1.0\u201d (c) 2026 Eedi Ltd. (<a href='https://www.eedi.com'>eedi.com</a>); "
      "all under <a href='https://creativecommons.org/licenses/by/4.0/'>CC BY 4.0</a>. Learning progressions from "
      "Student Achievement Partners (CC0). None of these sources endorses Stepwise; not for grading or placement.</p>"
      "</footer>")
    w("</body></html>")
    return "\n".join(out)


def build_report(conn, title: Optional[str] = None) -> str:
    return render(gather(conn), title)
