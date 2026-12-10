// Port of src/stepwise/procedures/decimals.py. Operands: [a, aPlaces, b, bPlaces, op] (op 0 = +, 1 = -).
import { addition } from "./addition";
import { E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, choice, norm, randint, same } from "./base";
import { subtraction } from "./subtraction";

/** n / 10**places with exactly `places` decimals. */
export function fmt(n: number, places: number): string {
  if (places === 0) return String(n);
  const s = String(n).padStart(places + 1, "0");
  return `${s.slice(0, -places)}.${s.slice(-places)}`;
}

/** Port of digits_only: the digit sequence without point, leading and trailing zeros. */
export function digitsOnly(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  const v = String(value).trim();
  if ((v.match(/\./g) || []).length > 1 || !/^[0-9]+$/.test(v.replace(".", ""))) return null;
  return v.replace(".", "").replace(/^0+/, "").replace(/0+$/, "") || "0";
}

function scaled(ops: number[]): [number, number, number] {
  const [a, pa, b, pb] = ops;
  const m = Math.max(pa, pb);
  return [a * 10 ** (m - pa), b * 10 ** (m - pb), m];
}

function inner(ops: number[]): [Procedure, Problem] {
  const [A, B] = scaled(ops);
  const proc = ops[4] === 0 ? addition : subtraction;
  return [proc, { procedure: proc.id, operands: [A, B] }];
}

function valueScaled(ops: number[]): number {
  const [A, B] = scaled(ops);
  return ops[4] === 0 ? A + B : A - B;
}

const parseDec = (s: string): [number, number] | null => {
  const m = /^([0-9]*)(?:\.([0-9]+))?$/.exec(s.trim());
  if (!m || !(m[1] || m[2])) return null;
  return [parseInt((m[1] || "") + (m[2] || ""), 10), (m[2] || "").length];
};

export const decimals: Procedure = {
  id: "decimals",
  name: "Adding and subtracting decimals",
  wholeSkill: "dec_addsub",

  validOperands(ops) {
    if (ops.length !== 5) return false;
    const [a, pa, b, pb, op] = ops;
    if (![0, 1].includes(op) || ![0, 1, 2].includes(pa) || ![0, 1, 2].includes(pb) || Math.max(pa, pb) === 0) return false;
    if (a < 1 || b < 1 || (a % 10 === 0 && pa > 0) || (b % 10 === 0 && pb > 0)) return false;
    const [A, B] = scaled(ops);
    return A < 100000 && (op === 0 ? addition : subtraction).validOperands([A, B]);
  },

  randomOperands(rng) {
    for (;;) {
      const op = randint(rng, 0, 1);
      const m = choice(rng, [1, 2, 2]);
      let pa = m;
      let pb = rng() < 0.6 ? randint(rng, 0, m - 1) : m;
      if (rng() < 0.5) [pa, pb] = [pb, pa];
      let a = randint(rng, 10 ** pa, 10 ** (pa + choice(rng, [1, 2])) - 1);
      const lo = pb === 0 ? 1 : 10 ** (pb - 1);
      let b = randint(rng, lo, Math.max(lo, 10 ** (pb + choice(rng, [0, 1, 1])) - 1));
      if (a * 10 ** pb < b * 10 ** pa) [a, pa, b, pb] = [b, pb, a, pa];
      if (this.validOperands([a, pa, b, pb, op])) return [a, pa, b, pb, op];
    }
  },

  // `align` asks for the number written out to m places: 2.5 for 2.50 is not yet right, 2.500 is.
  accepts(step, value, expected) {
    if (step.kind === "align" && value !== null && expected !== null) {
      const frac = String(value).trim().split(".")[1] ?? "";
      return same(value, expected) && frac.length >= step.meta.places;
    }
    return same(value, expected);
  },

  expectedSteps(p: Problem, prior?: Prior): Step[] {
    const [a, pa, b, pb] = p.operands;
    const [, , m] = scaled(p.operands);
    const [proc, ip] = inner(p.operands);
    const steps: Step[] = [];
    let misaligned = false;
    if (pa !== pb) {
      const [short, sp] = pa < pb ? [a, pa] : [b, pb];
      steps.push({ index: 0, kind: "align", skill: "dec_align", expected: fmt(short * 10 ** (m - sp), m),
        meta: { number: fmt(short, sp), places: m, right_aligned: fmt(short, m), which: pa < pb ? "top" : "bottom" } });
      if (prior !== undefined && 0 in prior) misaligned = !same(prior[0], steps[0].expected);
    }
    const off = steps.length;
    let innerPrior: Prior | undefined;
    if (prior !== undefined) {
      innerPrior = {};
      for (const [k, v] of Object.entries(prior)) if (Number(k) >= off) innerPrior[Number(k) - off] = v;
    }
    for (const s of proc.expectedSteps(ip, innerPrior)) {
      steps.push({ index: s.index + off, kind: s.kind, skill: s.skill, expected: misaligned ? null : s.expected,
        meta: { ...s.meta, inner: s.index } });
    }
    const cols = steps.slice(off).filter((s) => s.kind !== "carry" && s.kind !== "regroup").sort((x, y) => y.meta.col - x.meta.col);
    let digits = String(valueScaled(p.operands));
    let expected: string | null = fmt(parseInt(digits, 10), m);
    if (prior !== undefined) {
      const written = cols.map((s) => {
        const v = prior[s.index];
        return asInt(v) !== null && norm(v).length === 1 ? norm(v) : null; // '07' is the digit 7
      });
      if (misaligned || written.some((w) => w === null)) expected = null;
      else {
        digits = String(parseInt(written.join(""), 10));
        expected = fmt(parseInt(digits, 10), m);
      }
    }
    steps.push({ index: steps.length, kind: "point", skill: "dec_point", expected, meta: { places: m, digits } });
    return steps;
  },

  classify(step, value, p, prior) {
    if (step.kind === "align") return digitsOnly(value) === digitsOnly(step.expected) ? "E_DEC_ALIGN" : E_UNCLASSIFIED;
    if (step.kind === "point") {
      const want = digitsOnly(this.expectedSteps(p, prior)[step.index].expected);
      return want !== null && digitsOnly(value) === want ? "E_DEC_POINT" : E_UNCLASSIFIED;
    }
    const [proc, ip] = inner(p.operands);
    const off = step.index - step.meta.inner;
    const innerSteps = proc.expectedSteps(ip);
    const innerPrior: Prior = {};
    for (const [k, v] of Object.entries(prior)) if (Number(k) >= off) innerPrior[Number(k) - off] = v;
    return proc.classify(innerSteps[step.meta.inner], value, ip, innerPrior);
  },

  finalCorrect(p, fv) {
    const last = this.expectedSteps(p).length - 1;
    const v = (fv[last] || "").trim();
    if (digitsOnly(v) === null) return false;
    return norm(v) === norm(fmt(valueScaled(p.operands), scaled(p.operands)[2]));
  },

  layout(p): Layout {
    const [, pa, , pb, op] = p.operands;
    const [A, B, m] = scaled(p.operands);
    const steps = this.expectedSteps(p);
    const n = Math.max(String(A).length, String(B).length) + 1;
    const cols = n + 2;
    const pointC = cols - 1 - m;
    const gc = (c: number) => (c < m ? cols - 1 - c : cols - 2 - c);
    const cells: Layout["cells"] = [];
    let r0 = 0;
    if (steps[0].kind === "align") {
      cells.push({ r: 0, c: 0, text: `${steps[0].meta.number} =`, w: Math.max(2, cols - 4), role: "label" });
      cells.push({ r: 0, c: Math.max(2, cols - 4), step: 0, w: Math.min(4, cols - 2) });
      r0 = 1;
    }
    // each number as the problem gives it (2.5, not 2.50): the points line up, the missing places stay empty
    for (const [row, num, places] of [[r0 + 1, A, pa], [r0 + 2, B, pb]] as [number, number, number][]) {
      const s = String(num).padStart(m + 1, "0");
      s.split("").reverse().forEach((ch, k) => { if (k >= m - places) cells.push({ r: row, c: gc(k), text: ch }); });
      if (places) cells.push({ r: row, c: pointC, text: "." });
    }
    cells.push({ r: r0 + 2, c: 0, text: op === 0 ? "+" : "−", role: "op" });
    for (const s of steps) {
      if (!("inner" in s.meta)) continue;
      if (s.kind === "carry" || s.kind === "regroup") {
        cells.push({ r: r0, c: gc(s.meta.col), step: s.index, w: 1, role: s.kind === "carry" ? "carry" : "borrow" });
      } else cells.push({ r: r0 + 3, c: gc(s.meta.col), step: s.index, w: 1 });
    }
    cells.push({ r: r0 + 3, c: pointC, text: "." });
    cells.push({ r: r0 + 4, c: 0, text: "=", role: "op" });
    cells.push({ r: r0 + 4, c: 1, step: steps[steps.length - 1].index, w: cols - 1 });
    return { rows: r0 + 5, cols, cells, lines: [{ type: "h", r: r0 + 3, c0: 0, c1: cols }] };
  },

  parseOperands(text) {
    const m = /^\s*([0-9.]+)\s*([+\-−])\s*([0-9.]+)\s*$/.exec(text.replace(/,/g, ".")); // decimal comma too
    if (!m) return null;
    const x = parseDec(m[1]), y = parseDec(m[3]);
    if (!x || !y) return null;
    return [x[0], x[1], y[0], y[1], m[2] === "+" ? 0 : 1];
  },

  describe(p) {
    const [a, pa, b, pb, op] = p.operands;
    const sign = op === 0 ? "+" : "−";
    const lead = pa !== pb ? "First write the number with fewer decimal places to the same number of places. " : "";
    return `Work out ${fmt(a, pa)} ${sign} ${fmt(b, pb)}. ${lead}Then work the columns and write the answer with its decimal point.`;
  },
};
