// Port of src/stepwise/procedures/addition.py (steps, classifier, layout).
import { E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, choice, digitsOf, joinedDigits, randint } from "./base";

function carriesOf(a: number, b: number): number[] {
  const da = digitsOf(a), db = digitsOf(b);
  const out: number[] = [];
  let c = 0;
  for (let i = 0; i < da.length; i++) {
    const s = da[i] + (i < db.length ? db[i] : 0) + c;
    c = Math.floor(s / 10);
    out.push(c);
  }
  return out;
}

export const addition: Procedure = {
  id: "addition",
  name: "Column addition",
  wholeSkill: "multi_addition",

  validOperands(ops) {
    if (ops.length !== 2) return false;
    const [a, b] = ops;
    return a >= 10 && a <= 9999 && b >= 1 && String(b).length <= String(a).length;
  },

  randomOperands(rng) {
    for (;;) {
      const n = choice(rng, [2, 3, 3, 4]);
      const a = randint(rng, 10 ** (n - 1), 10 ** n - 1);
      const nb = rng() < 0.6 ? n : Math.max(1, n - 1);
      const b = randint(rng, nb > 1 ? 10 ** (nb - 1) : 1, 10 ** nb - 1);
      if (this.validOperands([a, b])) return [a, b];
    }
  },

  expectedSteps(p: Problem, prior?: Prior): Step[] {
    const [a, b] = p.operands;
    const da = digitsOf(a), db = digitsOf(b);
    const carries = carriesOf(a, b);
    const n = da.length;
    const steps: Step[] = [];
    const carryBox: Record<number, number> = {};
    for (let c = 0; c < n; c++) {
      const top = da[c], bot = c < db.length ? db[c] : 0;
      const cinCorrect = c > 0 ? carries[c - 1] : 0;
      let cin = cinCorrect;
      if (prior !== undefined && c in carryBox) {
        const w = asInt(prior[carryBox[c]]);
        cin = w !== null && w <= 9 ? w : cinCorrect;
      }
      const colSum = top + bot + cin;
      const involved = cinCorrect > 0 || carries[c] > 0;
      const neighbours = [c - 1, c + 1].filter((x) => x >= 0 && x < db.length).map((x) => db[x]);
      steps.push({ index: steps.length, kind: "add_column", skill: involved ? "add_carry" : "add_no_carry",
        expected: String(colSum % 10), meta: { col: c, top, bottom: bot, carry_in_used: cin, carry_out: carries[c] > 0,
          column_sum: colSum, involved, neighbour_bottoms: neighbours } });
      if (carries[c] > 0) {
        if (c < n - 1) {
          carryBox[c + 1] = steps.length;
          steps.push({ index: steps.length, kind: "carry", skill: "add_carry", expected: String(Math.floor(colSum / 10)), meta: { col: c + 1 } });
        } else {
          steps.push({ index: steps.length, kind: "lead_digit", skill: "add_carry", expected: String(Math.floor(colSum / 10)), meta: { col: n } });
        }
      }
    }
    if (prior === undefined) return steps;
    for (const s of steps) if ((s.kind === "carry" || s.kind === "lead_digit") && s.expected === "0") s.expected = null;
    return steps;
  },

  classify(step, value, p, prior) {
    if (step.kind === "carry" || step.kind === "lead_digit") return "E_ADD_CARRY";
    const v = asInt(value);
    const g = this.expectedSteps(p, prior)[step.index];
    const m = g.meta;
    if (m.involved) return v !== null ? "E_ADD_CARRY" : E_UNCLASSIFIED;
    if (v === null || v > 9) return E_UNCLASSIFIED;
    if ((m.neighbour_bottoms as number[]).some((nb) => (m.top + nb + m.carry_in_used) % 10 === v)) return "E_PLACE_VALUE";
    const exp = asInt(g.expected);
    if (exp !== null && Math.abs(v - exp) <= 2) return "E_ADD_BASIC";
    return E_UNCLASSIFIED;
  },

  finalCorrect(p, fv) {
    const cols = this.expectedSteps(p).filter((s) => s.kind === "add_column" || s.kind === "lead_digit")
      .sort((x, y) => y.meta.col - x.meta.col);
    const written = joinedDigits(cols.map((s) => fv[s.index]));
    return /^[0-9]+$/.test(written) && parseInt(written, 10) === p.operands[0] + p.operands[1];
  },

  layout(p): Layout {
    const [a, b] = p.operands;
    const sa = String(a), sb = String(b);
    const n = sa.length;
    const cols = n + 2;
    const col = (c: number) => cols - 1 - c;
    const cells: Layout["cells"] = [];
    sa.split("").forEach((ch, i) => cells.push({ r: 1, c: cols - n + i, text: ch }));
    cells.push({ r: 2, c: 0, text: "+", role: "op" });
    sb.split("").forEach((ch, i) => cells.push({ r: 2, c: cols - sb.length + i, text: ch }));
    for (const st of this.expectedSteps(p)) {
      if (st.kind === "carry") cells.push({ r: 0, c: col(st.meta.col), step: st.index, w: 1, role: "carry" });
      else cells.push({ r: 3, c: col(st.meta.col), step: st.index, w: 1 });
    }
    return { rows: 4, cols, cells, lines: [{ type: "h", r: 3, c0: 0, c1: cols }] };
  },

  describe(p) {
    return `Add ${p.operands[0]} and ${p.operands[1]}. Write carries in the small boxes above.`;
  },
};
