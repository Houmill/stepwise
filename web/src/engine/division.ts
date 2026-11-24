// Port of src/stepwise/procedures/division.py (steps, classifier, layout).
import { classifySubtraction, needsRegroup, plausibleProducts } from "./arith";
import {
  joinedDigits,
  E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, choice, fdiv, randint,
} from "./base";

const factsSkill = (d: number) => (d <= 5 ? "mult_facts_low" : "mult_facts_high");

function plan(n: number, d: number): [number, number] {
  const s = String(n);
  for (let pos = 0; pos < s.length; pos++) {
    const partial = parseInt(s.slice(0, pos + 1), 10);
    if (partial >= d) return [pos, partial];
  }
  throw new Error("dividend smaller than divisor");
}

export const longDivision: Procedure = {
  id: "long_division",
  name: "Long division",
  wholeSkill: "long_division",

  validOperands([n, d]) {
    return n >= 10 && n <= 9999 && d >= 2 && d <= 9 && n >= d;
  },

  randomOperands(rng) {
    const nd = choice(rng, [2, 3, 3, 4]);
    return [randint(rng, 10 ** (nd - 1), 10 ** nd - 1), randint(rng, 2, 9)];
  },

  expectedSteps(p: Problem, priorEntries?: Prior): Step[] {
    const [n, d] = p.operands;
    const s = String(n);
    let [pos0, partial] = plan(n, d);
    const qdigits = String(fdiv(n, d));
    const steps: Step[] = [];
    const gp = priorEntries !== undefined;
    const prior = priorEntries || {};
    let partialGp: number | null = partial;
    let lastSub: number | null = null;
    let k = 0;
    for (let pos = pos0; pos < s.length; pos++) {
      const q = fdiv(partial, d);
      const prod = q * d;
      const diff = partial - prod;
      // estimate
      let idx = steps.length;
      let eEst: number | null;
      if (gp) {
        eEst = partialGp === null ? null : fdiv(partialGp, d);
        if (eEst !== null && eEst > 9) eEst = null;
      } else eEst = q;
      const nxt = q === 0 && k + 1 < qdigits.length ? qdigits[k + 1] : null;
      steps.push({
        index: idx, kind: "estimate", skill: q === 0 ? "zero_in_quotient" : "quotient_estimate",
        expected: eEst === null ? null : String(eEst),
        meta: { k, pos, partial, partial_prior: partialGp, next_quotient_digit: nxt },
      });
      let qVal: number | null = gp ? asInt(prior[idx]) : q;
      if (qVal === null) qVal = eEst;
      // multiply
      idx = steps.length;
      const eMul: number | null = qVal === null ? null : qVal * d;
      steps.push({
        index: idx, kind: "multiply", skill: factsSkill(d), expected: eMul === null ? null : String(eMul),
        meta: { k, pos, _q_prior: qVal, width: String(partial).length },
      });
      let mVal: number | null = gp ? asInt(prior[idx]) : prod;
      if (mVal === null) mVal = eMul;
      // subtract
      idx = steps.length;
      const eSub: number | null = partialGp === null || mVal === null || mVal > partialGp ? null : partialGp - mVal;
      steps.push({
        index: idx, kind: "subtract", skill: needsRegroup(partial, prod) ? "sub_regroup" : "sub_no_regroup",
        expected: eSub === null ? null : String(eSub),
        meta: { k, pos, _a_prior: partialGp, _b_prior: mVal, width: String(partial).length },
      });
      let sv: number | null = gp ? asInt(prior[idx]) : diff;
      if (sv === null) sv = eSub;
      lastSub = sv;
      // bring down
      if (pos + 1 < s.length) {
        idx = steps.length;
        const digit = s[pos + 1];
        steps.push({ index: idx, kind: "bring_down", skill: "place_value", expected: digit, meta: { k, pos: pos + 1 } });
        let bv: number | null = gp ? asInt(prior[idx]) : parseInt(digit, 10);
        if (bv === null || bv > 9) bv = parseInt(digit, 10);
        partialGp = sv === null ? null : sv * 10 + bv;
        partial = diff * 10 + parseInt(digit, 10);
      }
      k++;
    }
    steps.push({ index: steps.length, kind: "remainder", skill: "remainder",
      expected: lastSub === null ? null : String(lastSub), meta: { k } });
    return steps;
  },

  classify(step, value, p, prior) {
    const d = p.operands[1];
    const v = asInt(value);
    const g = this.expectedSteps(p, prior)[step.index];
    if (step.kind === "estimate") {
      const partial = g.meta.partial_prior;
      if (v === null || v > 9 || partial === null) return E_UNCLASSIFIED;
      if (g.expected === "0" && v !== 0) return "E_ZERO_OMITTED";
      if (v * d > partial) return "E_EST_HIGH";
      if (partial - v * d >= d) return "E_EST_LOW";
      return E_UNCLASSIFIED;
    }
    if (step.kind === "multiply") {
      const q = g.meta._q_prior;
      if (v === null || q === null) return E_UNCLASSIFIED;
      return plausibleProducts(q, d).has(v) ? "E_MULT_FACT" : E_UNCLASSIFIED;
    }
    if (step.kind === "subtract") {
      const a = g.meta._a_prior, b = g.meta._b_prior;
      if (v === null || a === null || b === null) return E_UNCLASSIFIED;
      const kind = classifySubtraction(a, b, v);
      return kind === "regroup" ? "E_SUB_REGROUP" : kind === "basic" ? "E_SUB_BASIC" : E_UNCLASSIFIED;
    }
    if (step.kind === "bring_down") return v !== null ? "E_BRING_DOWN" : E_UNCLASSIFIED;
    if (step.kind === "remainder") return v !== null ? "E_REMAINDER" : E_UNCLASSIFIED;
    return E_UNCLASSIFIED;
  },

  finalCorrect(p, fv) {
    const steps = this.expectedSteps(p);
    const quotient = joinedDigits(steps.filter((s) => s.kind === "estimate").map((s) => fv[s.index]));
    const rem = steps.find((s) => s.kind === "remainder")!;
    const [n, d] = p.operands;
    return quotient === String(fdiv(n, d)) && asInt(fv[rem.index]) === n % d;
  },

  layout(p): Layout {
    const [n, d] = p.operands;
    const s = String(n);
    const steps = this.expectedSteps(p);
    const off = String(d).length + 1;
    const col = (pos: number) => off + pos;
    const cells: Layout["cells"] = [];
    const lines: Layout["lines"] = [];
    String(d).split("").forEach((ch, i) => cells.push({ r: 1, c: i, text: ch }));
    cells.push({ r: 1, c: off - 1, text: ")", role: "bracket" });
    s.split("").forEach((ch, i) => cells.push({ r: 1, c: col(i), text: ch }));
    lines.push({ type: "h", r: 1, c0: off, c1: off + s.length });
    let row = 2;
    for (const st of steps) {
      if (st.kind === "estimate") cells.push({ r: 0, c: col(st.meta.pos), step: st.index, w: 1 });
      else if (st.kind === "multiply") {
        const w = st.meta.width;
        cells.push({ r: row, c: col(st.meta.pos) - w + 1, step: st.index, w, prefix: "−" });
      } else if (st.kind === "subtract") {
        const w = st.meta.width;
        lines.push({ type: "h", r: row + 1, c0: col(st.meta.pos) - w + 1, c1: col(st.meta.pos) + 1 });
        cells.push({ r: row + 1, c: col(st.meta.pos) - w + 1, step: st.index, w });
      } else if (st.kind === "bring_down") {
        cells.push({ r: row + 1, c: col(st.meta.pos), step: st.index, w: 1, role: "bring_down" });
        row += 2;
      } else if (st.kind === "remainder") {
        cells.push({ r: 0, c: off + s.length, text: "R", role: "label" });
        cells.push({ r: 0, c: off + s.length + 1, step: st.index, w: 1 });
      }
    }
    return { rows: row + 2, cols: off + s.length + 2, cells, lines };
  },
};
