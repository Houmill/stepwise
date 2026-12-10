// Port of src/stepwise/procedures/multiplication.py (steps, classifier, layout).
import { plausibleProducts } from "./arith";
import { E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, choice, digitsOf, fdiv, joinedDigits, randint } from "./base";

const facts = (x: number, y: number) => (Math.max(x, y) >= 6 ? "mult_facts_high" : "mult_facts_low");

function neighboursOf(raw: number): number[] {
  const res = new Set<number>();
  for (let a = 0; a < 10; a++) for (let b = 0; b < 10; b++) if (a * b === raw) plausibleProducts(a, b).forEach((v) => res.add(v));
  return [...res].sort((x, y) => x - y);
}

function inferProduct(raw: number, cin: number, written: number | null, last: boolean): number {
  const t = raw + cin;
  if (written === null) return t;
  if (last) return written;
  if (written === t % 10) return t;
  const cands = [...new Set(neighboursOf(raw).map((v) => v + cin))]
    .sort((x, y) => Math.abs(x - t) - Math.abs(y - t) || x - y);
  for (const p of cands) if (p % 10 === written) return p;
  return t;
}

export const multiplication: Procedure = {
  id: "multiplication",
  name: "Multi-digit multiplication",
  wholeSkill: "multi_multiplication",

  validOperands([a, b]) {
    return a >= 10 && a <= 999 && b >= 2 && b <= 99;
  },

  randomOperands(rng) {
    const na = choice(rng, [2, 3]);
    const nb = choice(rng, [1, 1, 2]);
    return [randint(rng, 10 ** (na - 1), 10 ** na - 1), randint(rng, nb === 1 ? 2 : 10, nb === 1 ? 9 : 99)];
  },

  expectedSteps(p: Problem, priorEntries?: Prior): Step[] {
    const [a, b] = p.operands;
    const da = digitsOf(a), db = digitsOf(b);
    const gp = priorEntries !== undefined;
    const prior = priorEntries || {};
    const steps: Step[] = [];
    const rowsGp: Record<number, number>[] = [];
    const rowsAbs: Record<number, number>[] = [];
    db.forEach((y, j) => {
      const rowGp: Record<number, number> = {};
      const rowAbs: Record<number, number> = {};
      for (let z = 0; z < j; z++) {
        const idx = steps.length;
        steps.push({ index: idx, kind: "shift", skill: "partial_products", expected: "0", meta: { row: j, col: z } });
        const v = gp ? asInt(prior[idx]) : 0;
        rowGp[z] = v === null ? 0 : v;
        rowAbs[z] = 0;
      }
      let cAbs = 0;
      let cGp: number | null = 0;
      da.forEach((x, i) => {
        const last = i === da.length - 1;
        const raw = x * y;
        const pAbs = raw + cAbs;
        const cinGp = cGp !== null ? cGp : cAbs;
        const pGp = raw + cinGp;
        const skill = cAbs > 0 ? "mult_carry" : facts(x, y);
        let idx = steps.length;
        const expAbs = last ? String(pAbs) : String(pAbs % 10);
        const expGp = last ? String(pGp) : String(pGp % 10);
        steps.push({ index: idx, kind: "multiply_digit", skill, expected: gp ? expGp : expAbs,
          meta: { row: j, i, col: i + j, x, y, raw, cin: gp ? cinGp : cAbs, last } });
        const w = gp ? asInt(prior[idx]) : null;
        const studentP = gp ? inferProduct(raw, cinGp, w, last) : pAbs;
        if (last) {
          const val = gp && w !== null ? w : gp ? pGp : pAbs;
          digitsOf(val).forEach((dg, k) => (rowGp[i + j + k] = dg));
          digitsOf(pAbs).forEach((dg, k) => (rowAbs[i + j + k] = dg));
        } else {
          rowGp[i + j] = gp && w !== null ? w : studentP % 10;
          rowAbs[i + j] = pAbs % 10;
          const carryAbs = fdiv(pAbs, 10);
          const carryGpExp = fdiv(studentP, 10);
          if (carryAbs > 0) {
            idx = steps.length;
            steps.push({ index: idx, kind: "carry", skill: "mult_carry", expected: gp ? String(carryGpExp) : String(carryAbs),
              meta: { row: j, i, col: i + j + 1 } });
            const cw = gp ? asInt(prior[idx]) : null;
            cGp = cw !== null ? cw : carryGpExp;
          } else cGp = 0; // no carry box: nothing written, nothing carried (as in addition)
          cAbs = carryAbs;
        }
      });
      rowsGp.push(rowGp);
      rowsAbs.push(rowAbs);
    });
    if (db.length > 1) {
      const ncols = String(a * b).length;
      let carryAbs = 0, carryGp = 0;
      for (let c = 0; c < ncols; c++) {
        const sAbs = rowsAbs.reduce((t, r) => t + (r[c] ?? 0), 0) + carryAbs;
        const last = c === ncols - 1;
        // the last column takes everything left, also digits of a student's row longer than the answer
        const sGp = rowsGp.reduce((t, r) => t + Object.entries(r).reduce((u, [k, d]) =>
          u + (+k === c || (last && +k > c) ? d * 10 ** (+k - c) : 0), 0), 0) + carryGp;
        const skill = carryAbs > 0 || sAbs >= 10 ? "add_carry" : "partial_products";
        const idx = steps.length;
        steps.push({ index: idx, kind: "add_column", skill,
          expected: gp ? (last ? String(sGp) : String(sGp % 10)) : (last ? String(sAbs) : String(sAbs % 10)),
          meta: { col: c, carry_in: gp ? carryGp : carryAbs, col_sum: gp ? sGp - carryGp : sAbs - carryAbs, last } });
        carryAbs = fdiv(sAbs, 10);
        carryGp = fdiv(sGp, 10);
      }
    }
    return steps;
  },

  classify(step, value, p, prior) {
    const v = asInt(value);
    const g = this.expectedSteps(p, prior)[step.index];
    const m = g.meta;
    if (step.kind === "shift") return "E_SHIFT";
    if (v === null) return E_UNCLASSIFIED;
    if (step.kind === "carry") return v <= 9 ? "E_MULT_CARRY" : E_UNCLASSIFIED;
    if (step.kind === "multiply_digit") {
      const shape = (x: number) => (m.last ? x : x % 10);
      if (m.cin > 0 && v === shape(m.raw)) return "E_MULT_CARRY";
      for (const q of plausibleProducts(m.x, m.y)) if (shape(q + m.cin) === v) return "E_MULT_FACT";
      // a wrong carry: any carry when the whole number is written, only the carry one off for a single digit
      const carries = m.last ? [0, 1, 2, 3, 4, 5, 6, 7, 8] : [m.cin - 1, m.cin + 1];
      for (const c2 of carries) if (c2 >= 0 && c2 !== m.cin && shape(m.raw + c2) === v) return "E_MULT_CARRY";
      return E_UNCLASSIFIED;
    }
    if (step.kind === "add_column") {
      const exp = asInt(g.expected);
      const shape = (x: number) => (m.last ? x : x % 10);
      if (m.carry_in > 0 && v === shape(m.col_sum)) return "E_ADD_CARRY";
      if (exp !== null && Math.abs(v - exp) <= 2) {
        const carries = m.carry_in > 0 || (!m.last && m.col_sum + m.carry_in >= 10);
        return carries || v - exp === 1 ? "E_ADD_CARRY" : "E_ADD_BASIC";
      }
      return E_UNCLASSIFIED;
    }
    return E_UNCLASSIFIED;
  },

  finalCorrect(p, fv) {
    const [a, b] = p.operands;
    const kind = String(b).length > 1 ? "add_column" : "multiply_digit";
    const cols = this.expectedSteps(p).filter((s) => s.kind === kind).sort((x, y) => y.meta.col - x.meta.col);
    const written = joinedDigits(cols.map((s) => fv[s.index]));
    return /^[0-9]+$/.test(written) && parseInt(written, 10) === a * b;
  },

  layout(p): Layout {
    const [a, b] = p.operands;
    const nb = String(b).length;
    const width = Math.max(String(a * b).length, String(a).length + nb) + 1;
    const col = (c: number) => width - 1 - c;
    const rA = nb, rB = rA + 1, rP0 = rB + 1;
    const cells: Layout["cells"] = [];
    String(a).split("").reverse().forEach((ch, i) => cells.push({ r: rA, c: col(i), text: ch }));
    cells.push({ r: rB, c: 0, text: "×", role: "op" });
    String(b).split("").reverse().forEach((ch, i) => cells.push({ r: rB, c: col(i), text: ch }));
    const lines: Layout["lines"] = [{ type: "h", r: rP0, c0: 0, c1: width }];
    const steps = this.expectedSteps(p);
    for (const st of steps) {
      const m = st.meta;
      if (st.kind === "carry") cells.push({ r: nb - 1 - m.row, c: col(m.col), step: st.index, w: 1, role: "carry" });
      else if (st.kind === "shift") cells.push({ r: rP0 + m.row, c: col(m.col), step: st.index, w: 1 });
      else if (st.kind === "multiply_digit") {
        const w = m.last ? (st.expected || "0").length : 1;
        cells.push({ r: rP0 + m.row, c: col(m.col + w - 1), step: st.index, w });
      }
    }
    let rows = rP0 + nb;
    if (nb > 1) {
      lines.push({ type: "h", r: rows, c0: 0, c1: width });
      cells.push({ r: rP0 + nb - 1, c: 0, text: "+", role: "op" });
      for (const st of steps) {
        if (st.kind === "add_column") {
          const w = st.meta.last ? (st.expected || "0").length : 1;
          cells.push({ r: rows, c: col(st.meta.col + w - 1), step: st.index, w });
        }
      }
      rows += 1;
    }
    return { rows, cols: width, cells, lines };
  },
};
