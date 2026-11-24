// Port of src/stepwise/procedures/subtraction.py (steps, classifier, layout).
import { E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, choice, digitsOf, joinedDigits, randint } from "./base";

function columns(a: number, b: number) {
  const da = digitsOf(a), db = digitsOf(b);
  const n = da.length;
  const eff = da.slice();
  const boxes: Record<number, { value: number; orig_top: number }> = {};
  const order: [string, number][] = [];
  const borrowed = Array(n).fill(false), lent = Array(n).fill(false), chainZero = Array(n).fill(false);
  for (let c = 0; c < n; c++) {
    const bot = c < db.length ? db[c] : null;
    if (bot !== null && eff[c] < bot) {
      let j = c + 1;
      while (eff[j] === 0) j++;
      eff[j] -= 1;
      lent[j] = true;
      for (let k = j - 1; k > c; k--) {
        eff[k] = 9; lent[k] = true; borrowed[k] = true; chainZero[k] = true;
      }
      for (let k = j; k > c; k--) {
        boxes[k] = { value: eff[k], orig_top: da[k] };
        order.push(["regroup", k]);
      }
      eff[c] += 10;
      borrowed[c] = true;
    }
    order.push(["column", c]);
  }
  return { da, db, eff, boxes, order, borrowed, lent, chainZero };
}

export const subtraction: Procedure = {
  id: "subtraction",
  name: "Column subtraction",
  wholeSkill: "multi_subtraction",

  validOperands([a, b]) {
    if (!(a >= 10 && a <= 9999 && b >= 1 && b < a)) return false;
    return a - b >= 10 ** (String(a).length - 1);
  },

  randomOperands(rng) {
    for (;;) {
      const n = choice(rng, [2, 3, 3, 4]);
      const a = randint(rng, 10 ** (n - 1), 10 ** n - 1);
      const nb = n > 2 ? choice(rng, [n, n, n - 1]) : n;
      const b = randint(rng, nb > 1 ? 10 ** (nb - 1) : 1, 10 ** nb - 1);
      if (this.validOperands([a, b])) return [a, b];
    }
  },

  expectedSteps(p: Problem, prior?: Prior): Step[] {
    const [a, b] = p.operands;
    const { da, db, eff, boxes, order, borrowed, lent, chainZero } = columns(a, b);
    const steps: Step[] = [];
    const boxIndex: Record<number, number> = {};
    for (const [kind, c] of order) {
      const idx = steps.length;
      if (kind === "regroup") {
        boxIndex[c] = idx;
        steps.push({ index: idx, kind: "regroup", skill: "sub_regroup", expected: String(boxes[c].value),
          meta: { col: c, orig_top: boxes[c].orig_top } });
        continue;
      }
      const bot = c < db.length ? db[c] : null;
      const involved = borrowed[c] || lent[c];
      const skind = bot === null ? "result_digit" : "subtract_column";
      const skill = bot === null ? (involved ? "sub_regroup" : "place_value") : (involved ? "sub_regroup" : "sub_no_regroup");
      let t: number | null;
      if (c in boxIndex) {
        t = prior !== undefined ? asInt(prior[boxIndex[c]]) : null;
        if (t === null) t = boxes[c].value;
      } else t = da[c];
      const plus = borrowed[c] && !chainZero[c] ? 10 : 0;
      const topUsed = t + plus;
      const val = topUsed - (bot ?? 0);
      let expected: string | null = val >= 0 && val <= 9 ? String(val) : null;
      if (prior === undefined) expected = String(eff[c] - (bot ?? 0));
      const neighbours = [c - 1, c + 1].filter((x) => x >= 0 && x < db.length && x !== c).map((x) => db[x]);
      steps.push({ index: idx, kind: skind, skill, expected, meta: {
        col: c, orig_top: da[c], bottom: bot, borrowed: borrowed[c], lent: lent[c], chain_zero: chainZero[c],
        top_used: topUsed, neighbour_bottoms: neighbours } });
    }
    return steps;
  },

  classify(step, value, p, prior) {
    const v = asInt(value);
    if (step.kind === "regroup") {
      if (v === null || v > 10) return E_UNCLASSIFIED;
      return step.meta.orig_top === 0 ? "E_REGROUP_ZERO" : "E_SUB_REGROUP";
    }
    if (v === null || v > 9) return E_UNCLASSIFIED;
    const g = this.expectedSteps(p, prior)[step.index];
    const m = g.meta;
    if (m.borrowed || m.lent) return m.chain_zero ? "E_REGROUP_ZERO" : "E_SUB_REGROUP";
    if (step.kind === "result_digit") return "E_PLACE_VALUE";
    if ((m.neighbour_bottoms as number[]).some((nb) => m.top_used - nb === v)) return "E_PLACE_VALUE";
    const exp = asInt(g.expected);
    if (exp !== null && Math.abs(v - exp) <= 2) return "E_SUB_BASIC";
    return E_UNCLASSIFIED;
  },

  finalCorrect(p, fv) {
    const cols = this.expectedSteps(p).filter((s) => s.kind !== "regroup").sort((x, y) => y.meta.col - x.meta.col);
    const written = joinedDigits(cols.map((s) => fv[s.index]));
    return /^[0-9]+$/.test(written) && parseInt(written, 10) === p.operands[0] - p.operands[1];
  },

  layout(p): Layout {
    const [a, b] = p.operands;
    const sa = String(a), sb = String(b);
    const cols = sa.length + 1;
    const col = (c: number) => cols - 1 - c;
    const cells: Layout["cells"] = [];
    sa.split("").forEach((ch, i) => cells.push({ r: 1, c: 1 + i, text: ch }));
    cells.push({ r: 2, c: 0, text: "−", role: "op" });
    sb.split("").forEach((ch, i) => cells.push({ r: 2, c: cols - sb.length + i, text: ch }));
    for (const st of this.expectedSteps(p)) {
      if (st.kind === "regroup") cells.push({ r: 0, c: col(st.meta.col), step: st.index, w: 1, role: "borrow" });
      else cells.push({ r: 3, c: col(st.meta.col), step: st.index, w: 1 });
    }
    return { rows: 4, cols, cells, lines: [{ type: "h", r: 3, c0: 0, c1: cols }] };
  },
};
