import { JudgedEntry, PROCEDURES, Problem, RawEntry, Step, judgeEntries } from "./engine";
import { openGraph, readAttempt, writeAttempt } from "./graph";
import { Capture, Ev, keysFromInput } from "./capture";
import { CLOSING, CONSENT, CONSENT_VERSION, StudyItem, participantNumber, plan, resume } from "./study";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const STUDY = new URLSearchParams(location.search).has("study");
// a study session is kept apart from practice sessions in this browser
const STORE_KEY = STUDY ? "stepwise.study.v1" : "stepwise.session.v1";
let studyCode = "";
let studyPlan: StudyItem[] = [];
let studyNext = 0;

type Event = Record<string, unknown> & { type: string; attempt_id: string };

interface Current {
  id: string;
  problem: Problem;
  steps: Step[];
  entries: RawEntry[];
  committed: Record<number, string>;
  lastAt: number;
  feedback: "end" | "step";
  done: boolean;
  start: Event; // emitted with the first entry, so an untouched problem leaves no attempt
  started: boolean;
}

let events: Event[] = JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
let cur: Current | null = null;
let graphReady = false;

// Every browser gets its own random pseudonym, kept across visits. A shared default would put
// several students under one alias, and their summaries would collide in the class store.
const ALIAS_KEY = "stepwise.alias.v1";

function currentAlias(): string {
  if (STUDY) return studyCode;
  const typed = ($("alias") as HTMLInputElement).value.trim();
  if (typed) {
    localStorage.setItem(ALIAS_KEY, typed);
    return typed;
  }
  let a = localStorage.getItem(ALIAS_KEY);
  if (!a) {
    a = `s-${Math.random().toString(36).slice(2, 6).padEnd(4, "0")}`;
    localStorage.setItem(ALIAS_KEY, a);
  }
  ($("alias") as HTMLInputElement).value = a;
  return a;
}

function save() {
  localStorage.setItem(STORE_KEY, JSON.stringify(events));
}

// Event format 2: behaviour events and `t` (ms since this page's session started), see capture.ts.
const capture = new Capture(
  () => performance.now(),
  (ev: Ev) => { events.push(ev as Event); save(); },
  () => ({
    student: currentAlias(),
    input: matchMedia("(pointer: coarse)").matches ? "touch" : "keyboard",
    viewport: `${innerWidth}x${innerHeight}`,
    feedback: ($("feedback") as HTMLSelectElement).value,
  }),
  () => new Date().toISOString(),
  `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
);

function emit(ev: Event) {
  capture.emit(ev);
}

function now(): string {
  return new Date().toISOString();
}

function parseOperands(pid: string, text: string): number[] | null {
  const proc = PROCEDURES[pid];
  if (proc.parseOperands) return proc.parseOperands(text);
  const ops = text.split(/[^0-9]+/).filter(Boolean).map((x) => parseInt(x, 10));
  return ops.length === 2 ? ops : null;
}

function describe(p: Problem): string {
  const [a, b] = p.operands;
  const proc = PROCEDURES[p.procedure];
  if (proc.describe) return proc.describe(p);
  if (p.procedure === "long_division") return `Divide ${a} by ${b}. Write each quotient digit, product, difference and brought-down digit, then the remainder.`;
  if (p.procedure === "subtraction") return `Subtract ${b} from ${a}. Write regrouped digits in the small boxes above.`;
  return `Multiply ${a} by ${b}. Write carries in the small boxes above.`;
}

function startProblem(item?: StudyItem) {
  if (cur && !cur.done && cur.entries.length) finish();
  const alias = currentAlias();
  const pid = item ? item.procedure : ($("procedure") as HTMLSelectElement).value;
  const proc = PROCEDURES[pid];
  let ops = item ? item.operands : parseOperands(pid, ($("operands") as HTMLInputElement).value);
  if (!ops || !proc.validOperands(ops)) {
    if (ops) setResult(`Those numbers are outside what this procedure supports; using a random problem.`, "");
    do ops = proc.randomOperands(Math.random); while (!proc.validOperands(ops));
  } else setResult("", "");
  const problem = { procedure: pid, operands: ops };
  const id = `${alias}-w${Date.now().toString(36)}`;
  const feedback = item ? item.feedback : (($("feedback") as HTMLSelectElement).value as "end" | "step");
  const start: Event = { type: "attempt_start", attempt_id: id, student: alias, problem: { procedure: pid, operands: ops }, at: now(), mode: "captured", feedback,
    ...(item ? { block: item.block, study_index: item.index, study_n: item.n } : {}) };
  cur = { id, problem, steps: proc.expectedSteps(problem), entries: [], committed: {}, lastAt: Date.now(), feedback, done: false, start, started: false };
  $("prompt").textContent = describe(problem);
  ($("finish") as HTMLButtonElement).disabled = false;
  renderGrid();
  refreshGraph();
  const first = document.querySelector<HTMLInputElement>("#grid input[data-step='0']");
  first?.focus();
}

function renderGrid() {
  if (!cur) return;
  const proc = PROCEDURES[cur.problem.procedure];
  const lay = proc.layout(cur.problem);
  const grid = $("grid");
  grid.innerHTML = "";
  grid.style.gridTemplateColumns = `repeat(${lay.cols}, 2.4rem)`;
  grid.style.gridTemplateRows = `repeat(${lay.rows}, auto)`;
  const place = (el: HTMLElement, r: number, c: number, w = 1) => {
    el.style.gridRow = `${r + 1}`;
    el.style.gridColumn = `${c + 1} / span ${w}`;
  };
  for (const cell of lay.cells.filter((x) => x.step === undefined)) {
    const el = document.createElement("div");
    el.className = `cell text ${cell.role ?? ""}`;
    el.textContent = cell.text ?? "";
    el.setAttribute("aria-hidden", "true");
    place(el, cell.r, cell.c, cell.w ?? 1);
    grid.appendChild(el);
  }
  for (const ln of lay.lines) {
    const el = document.createElement("div");
    el.className = "hline";
    place(el, ln.r, ln.c0, ln.c1 - ln.c0);
    grid.appendChild(el);
  }
  // inputs in step order, so Tab follows the procedure
  const boxes = lay.cells.filter((x) => x.step !== undefined).sort((x, y) => x.step! - y.step!);
  const aid = cur.id;
  const attempt = cur;
  for (const cell of boxes) {
    const st = cur.steps[cell.step!];
    const wrap = document.createElement("div");
    wrap.className = `box ${cell.role ?? ""}`;
    wrap.dataset.step = String(st.index);
    if (cell.prefix) {
      const pre = document.createElement("span");
      pre.className = "prefix";
      pre.textContent = cell.prefix;
      wrap.appendChild(pre);
    }
    const input = document.createElement("input");
    const decimal = st.kind === "align" || st.kind === "point";
    input.inputMode = decimal ? "decimal" : "numeric";
    input.autocomplete = "off";
    input.setAttribute("pattern", decimal ? "[0-9.]*" : "[0-9]*");
    // Long enough for any value a student can reach, including one carried forward from their own earlier
    // mistake (a remainder of 187); a shorter limit would cut the value silently.
    input.maxLength = decimal ? 8 : 6;
    // Digits only (and a point in decimal boxes): a stray letter is a typo, not evidence about a skill.
    // A decimal comma is written as a point, so "3,10" is judged as the 3.10 the student meant.
    input.addEventListener("input", (e) => {
      if (!attempt.done) {
        const ie = e as InputEvent;
        for (const k of keysFromInput(ie.inputType || "", ie.data)) capture.attempt(aid, { type: "key", step_index: st.index, ...k });
      }
      const clean = decimal ? input.value.replace(/,/g, ".").replace(/[^0-9.]/g, "") : input.value.replace(/[^0-9]/g, "");
      if (clean !== input.value) input.value = clean;
    });
    input.dataset.step = String(st.index);
    input.setAttribute("aria-label", `Step ${st.index + 1}: ${st.kind.replace("_", " ")}`);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        commit(st.index, input.value);
        focusNext(st.index);
      }
    });
    input.addEventListener("focus", () => { if (!attempt.done) capture.attempt(aid, { type: "focus", step_index: st.index }); });
    input.addEventListener("blur", () => {
      commit(st.index, input.value);
      if (!attempt.done) capture.attempt(aid, { type: "blur", step_index: st.index });
    });
    wrap.appendChild(input);
    place(wrap, cell.r, cell.c, cell.w ?? 1);
    grid.appendChild(wrap);
  }
}

function focusNext(index: number) {
  const next = document.querySelector<HTMLInputElement>(`#grid input[data-step='${index + 1}']`);
  if (next) next.focus();
  else $("finish").focus();
}

function commit(index: number, raw: string) {
  if (!cur || cur.done) return;
  const value = raw.trim();
  if (!value || cur.committed[index] === value) return;
  const prev = [...cur.entries].reverse().find((e) => e.step_index === index);
  const t = Date.now();
  const entry: RawEntry = { entry_id: `${cur.id}:e${cur.entries.length}`, step_index: index, value, at: now() };
  if (!cur.started) {
    emit(cur.start);
    cur.started = true;
    capture.started(cur.id);
  }
  emit({ type: "entry", attempt_id: cur.id, entry_id: entry.entry_id, step_index: index,
    step_kind: cur.steps[index].kind, value, at: entry.at, ms_since_prev: t - cur.lastAt, replaces: prev ? prev.entry_id : null,
    t: capture.t() });
  cur.lastAt = t;
  cur.entries.push(entry);
  cur.committed[index] = value;
  const box = document.querySelector(`#grid .box[data-step='${index}']`);
  if (prev) box?.classList.add("changed");
  if (cur.feedback === "step") {
    markBoxes();
    const shown = [...judged().judged].reverse().find((e) => e.step_index === index);
    if (shown && shown.correct_given_prior !== null)
      capture.attempt(cur.id, { type: "feedback_shown", step_index: index, correct: shown.correct_given_prior });
  }
  refreshGraph();
}

function judged(): { judged: JudgedEntry[]; finalCorrect: boolean } {
  return cur ? judgeEntries(cur.problem, cur.entries) : { judged: [], finalCorrect: false };
}

function markBoxes() {
  const latest: Record<number, JudgedEntry> = {};
  for (const e of judged().judged) latest[e.step_index] = e;
  document.querySelectorAll<HTMLElement>("#grid .box").forEach((b) => {
    const e = latest[Number(b.dataset.step)];
    b.classList.toggle("ok", !!e && e.correct_given_prior === true);
    b.classList.toggle("bad", !!e && e.correct_given_prior === false);
  });
}

function finish() {
  if (!cur || cur.done) return;
  document.querySelectorAll<HTMLInputElement>("#grid input").forEach((i) => commit(Number(i.dataset.step), i.value));
  const { judged: j, finalCorrect } = judged();
  if (cur.started) {
    capture.attempt(cur.id, { type: "feedback_shown", step_index: null, correct: finalCorrect });
    emit({ type: "attempt_end", attempt_id: cur.id, at: now(), t: capture.t() });
  }
  cur.done = true;
  markBoxes();
  // With a right answer an empty box (a carry done in the head) is not worth flagging.
  document.querySelectorAll<HTMLElement>("#grid .box").forEach((b) =>
    b.classList.toggle("empty", !finalCorrect && !b.querySelector("input")?.value.trim()));
  const wrongFirst = j.filter((e) => e.is_first && e.correct_given_prior === false).length;
  const red = document.querySelectorAll("#grid .box.bad").length;
  const empty = document.querySelectorAll("#grid .box.empty").length;
  const why = [
    red ? "Boxes marked red were wrong given what came before them." : "",
    empty ? `${empty} ${empty === 1 ? "box was" : "boxes were"} left empty (dashed outline).` : "",
  ].filter(Boolean).join(" ");
  setResult(finalCorrect
    ? `Right answer. ${wrongFirst ? `${wrongFirst} step(s) were first written differently.` : "Every step right first time."}`
    : `The answer is not right yet.${why ? ` ${why}` : ""}`, finalCorrect ? "ok" : "bad");
  document.querySelectorAll<HTMLInputElement>("#grid input").forEach((i) => (i.readOnly = true));
  ($("finish") as HTMLButtonElement).disabled = true;
  if (STUDY) {
    $("next").hidden = false;
    $("next").textContent = studyNext < studyPlan.length ? "Next problem" : "Continue";
    $("next").focus();
  }
  refreshGraph();
}

// ---- study mode ----------------------------------------------------------------
function studyStep() {
  $("next").hidden = true;
  if (studyNext >= studyPlan.length) return showClosing();
  const item = studyPlan[studyNext++];
  $("progress").hidden = false;
  $("progress").textContent = `Problem ${item.n + 1} of ${studyPlan.length}${item.block === "warmup" ? " (warm-up, not counted)" : ""} · ` +
    (item.feedback === "end" ? "right or wrong is shown when you finish the problem" : "right or wrong is shown after each box");
  startProblem(item);
}

function showClosing() {
  $("progress").textContent = "All problems done.";
  ($("finish") as HTMLButtonElement).hidden = true;
  $("grid").innerHTML = "";
  $("prompt").textContent = "";
  setResult("", "");
  const qs = $("closingqs");
  qs.innerHTML = "";
  for (const q of CLOSING) {
    const fs = document.createElement("fieldset");
    const lg = document.createElement("legend");
    lg.textContent = q.question;
    fs.appendChild(lg);
    for (const o of q.options) {
      const l = document.createElement("label");
      const r = document.createElement("input");
      r.type = "radio";
      r.name = q.id;
      r.value = o;
      l.append(r, ` ${o}`);
      fs.appendChild(l);
    }
    qs.appendChild(fs);
  }
  $("closing").hidden = false;
}

function setupStudy() {
  document.body.classList.add("study");
  $("studypanel").hidden = false;
  $("consenttext").textContent = CONSENT;
  $("clear").textContent = "Delete my session from this browser";
  $("next").addEventListener("click", studyStep);
  $("closing").addEventListener("submit", (e) => {
    e.preventDefault();
    const answers: Record<string, string | null> = {};
    for (const q of CLOSING) answers[q.id] = (document.querySelector<HTMLInputElement>(`input[name='${q.id}']:checked`))?.value ?? null;
    capture.emit({ type: "closing", answers, at: now() });
    $("closing").hidden = true;
    $("studydone").hidden = false;
  });
  const back = resume(events);
  if (back) {
    studyCode = back.code;
    studyPlan = plan(studyCode);
    studyNext = back.next;
    $("consent").hidden = true;
    document.body.classList.add("agreed");
    studyStep();
    return;
  }
  $("agree").addEventListener("click", () => {
    const code = ($("code") as HTMLInputElement).value.trim();
    if (participantNumber(code) === null) {
      $("consentmsg").textContent = "Please enter the code name you were given (p followed by two digits), not your name.";
      return;
    }
    studyCode = code;
    studyPlan = plan(code);
    capture.emit({ type: "consent", participant: code, version: CONSENT_VERSION, at: now() });
    $("consent").hidden = true;
    document.body.classList.add("agreed");
    studyStep();
  });
}

function setResult(text: string, cls: string) {
  const r = $("result");
  r.textContent = text;
  r.className = `result ${cls}`;
}

function download() {
  const blob = new Blob([events.map((e) => JSON.stringify(e)).join("\n") + "\n"], { type: "application/x-ndjson" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `stepwise-session-${new Date().toISOString().slice(0, 10)}.jsonl`;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// ---- graph panel -----------------------------------------------------------
const SVG = "http://www.w3.org/2000/svg";
const SHORT: Record<string, string> = {
  estimate: "estimate", multiply: "multiply", subtract: "subtract", bring_down: "bring dn", remainder: "remain.",
  regroup: "regroup", subtract_column: "column", result_digit: "digit", multiply_digit: "multiply",
  carry: "carry", shift: "shift", add_column: "add", lead_digit: "lead",
  align: "align", point: "point", common_den: "common", convert_num1: "convert", convert_num2: "convert",
  combine_num: "combine", result_den: "denom.", simplify_num: "simplify", simplify_den: "simplify",
  mul_num: "num ×", mul_den: "den ×",
};

function el(tag: string, attrs: Record<string, string | number>, parent: Element, text?: string): SVGElement {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  if (text !== undefined) e.textContent = text;
  parent.appendChild(e);
  return e;
}

function refreshGraph() {
  const view = $("graphview");
  if (!cur || !graphReady) return;
  const { judged: j } = judged();
  writeAttempt(currentAlias(), cur.id, cur.problem, cur.steps, j);
  const g = readAttempt(cur.id);
  $("counts").textContent = `· ${g.counts.nodes} nodes, ${g.counts.relationships} relationships in the browser store`;
  const colW = Math.max(46, Math.min(58, Math.floor((view.clientWidth - 12) / Math.max(1, g.steps.length))));
  const stepY = 62, entryY = 118;
  const skills = [...new Set(g.steps.map((s) => s.skill))];
  const errors = [...new Set(g.entries.filter((e) => e.error).map((e) => e.error!))];
  const perStep: Record<string, number> = {};
  const pillW = (t: string) => t.length * 6.4 + 16;
  const skillPos: Record<string, number> = {};
  let sx = 6;
  for (const s of skills) { skillPos[s] = sx; sx += pillW(s) + 6; }
  const errW = 112;
  const svg = document.createElementNS(SVG, "svg");
  const maxStack = Math.max(1, ...Object.values(g.entries.reduce((m, e) => ((m[e.step] = (m[e.step] || 0) + 1), m), {} as Record<string, number>)));
  const errY = entryY + (maxStack - 1) * 32 + 44;
  const width = Math.max(g.steps.length * colW + 12, sx, errors.length * (errW + 8) + 12);
  const height = errY + 30;
  svg.setAttribute("width", String(width));
  svg.setAttribute("height", String(height));
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Graph: ${g.steps.length} steps, ${g.entries.length} entries, ${errors.length} error types`);
  const edges = el("g", {}, svg);
  const skillMid = (s: string) => skillPos[s] + pillW(s) / 2;
  const stepX = (i: number) => 6 + i * colW;
  const errX = (e: string) => 6 + errors.indexOf(e) * (errW + 8);
  for (const s of skills) {
    const gg = el("g", { class: "skill" }, svg);
    el("rect", { x: skillPos[s], y: 4, width: pillW(s), height: 20, rx: 10 }, gg);
    el("text", { x: skillMid(s), y: 18, "text-anchor": "middle" }, gg, s);
  }
  const entryPos: Record<string, [number, number]> = {};
  for (const st of g.steps) {
    const x = stepX(st.index);
    const cx = x + (colW - 4) / 2;
    el("path", { class: "edge", d: `M${cx},${stepY} C${cx},40 ${skillMid(st.skill)},44 ${skillMid(st.skill)},24` }, edges);
    const gg = el("g", { class: "step" }, svg);
    el("rect", { x, y: stepY, width: colW - 4, height: 30, rx: 4 }, gg);
    el("text", { x: cx, y: stepY + 12, "text-anchor": "middle" }, gg, `#${st.index + 1}`);
    el("text", { x: cx, y: stepY + 24, "text-anchor": "middle", class: "small" }, gg, SHORT[st.kind] ?? st.kind);
  }
  for (const e of g.entries) {
    const st = g.steps.find((s) => s.id === e.step)!;
    const k = (perStep[e.step] = (perStep[e.step] ?? -1) + 1);
    const x = stepX(st.index) + (colW - 4) / 2, y = entryY + k * 32;
    entryPos[e.id] = [x, y];
    el("line", { class: "edge", x1: x, y1: stepY + 30, x2: x, y2: y - 13 }, edges);
    const gg = el("g", { class: `entry ${e.ok === false ? "wrong" : e.ok === null ? "unjudged" : ""}` }, svg);
    el("circle", { cx: x, cy: y, r: 13 }, gg);
    const label = e.value.length > 4 ? `${e.value.slice(0, 4)}…` : e.value;
    el("text", { x, y: y + 4, "text-anchor": "middle", style: `font-size: ${e.value.length > 3 ? 8 : e.value.length > 2 ? 10 : 12}px` }, gg, label);
    if (e.error) el("path", { class: "edge", d: `M${x},${y + 13} L${errX(e.error) + errW / 2},${errY}` }, edges);
  }
  for (const e of g.entries) {
    if (e.replacedBy && entryPos[e.replacedBy]) {
      const [x1, y1] = entryPos[e.id], [x2, y2] = entryPos[e.replacedBy];
      el("path", { class: "edge replaced", d: `M${x1 + 13},${y1} C${x1 + 30},${y1} ${x2 + 30},${y2} ${x2 + 13},${y2}` }, edges);
    }
  }
  for (const er of errors) {
    const gg = el("g", { class: "err" }, svg);
    el("rect", { x: errX(er), y: errY, width: errW, height: 22, rx: 4 }, gg);
    el("text", { x: errX(er) + errW / 2, y: errY + 15, "text-anchor": "middle" }, gg, er);
  }
  view.replaceChildren(svg);
}

// ---- wiring ------------------------------------------------------------------
$("new").addEventListener("click", () => startProblem());
$("finish").addEventListener("click", finish);
$("download").addEventListener("click", download);
$("clear").addEventListener("click", () => {
  if (confirm("Delete the stored session from this browser?")) {
    events = [];
    save();
    capture.reset();
    if (STUDY) return location.reload();
    // The problem on screen began in the deleted events; its later entries would have no attempt_start
    // and the importer would refuse the whole file. Start a fresh problem instead.
    cur = null;
    startProblem();
    setResult("Stored session cleared. A new problem was started.", "");
  }
});
document.addEventListener("visibilitychange", () => capture.visibility(document.hidden ? "hidden" : "visible"));
const params = new URLSearchParams(location.search);
if (params.get("procedure")) ($("procedure") as HTMLSelectElement).value = params.get("procedure")!;
if (params.get("operands")) ($("operands") as HTMLInputElement).value = params.get("operands")!;
if (params.get("feedback")) ($("feedback") as HTMLSelectElement).value = params.get("feedback")!;

if (STUDY) setupStudy();
openGraph()
  .then(() => { graphReady = true; refreshGraph(); document.body.dataset.graph = "ready"; })
  .catch((e) => { $("graphview").textContent = `The in-browser graph could not start: ${e}`; document.body.dataset.graph = "failed"; });
if (!STUDY) startProblem();
