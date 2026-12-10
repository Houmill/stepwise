// Port of src/stepwise/procedures/fractions.py: add/subtract [n1, d1, n2, d2, op] and multiply [n1, d1, n2, d2].
import { plausibleProducts } from "./arith";
import { E_UNCLASSIFIED, Layout, Prior, Problem, Procedure, Step, asInt, gcd, lcm, randint, same } from "./base";

function simplifySteps(steps: Step[], num: number | null, den: number | null, prior?: Prior) {
  const ok = num !== null && den !== null && num > 0 && den > 0;
  const g = ok ? gcd(num!, den!) : 1;
  const meta = { num, den, g };
  // given prior, the denominator is expected divided by the same factor the student's numerator was
  let expDen = ok ? den! / g : null;
  const wrote = prior !== undefined ? asInt(prior[steps.length]) : null;
  if (ok && wrote && num! % wrote === 0 && den! % (num! / wrote) === 0) expDen = den! / (num! / wrote);
  steps.push({ index: steps.length, kind: "simplify_num", skill: "frac_simplify", expected: ok ? String(num! / g) : null, meta: { ...meta } });
  steps.push({ index: steps.length, kind: "simplify_den", skill: "frac_simplify", expected: expDen === null ? null : String(expDen), meta: { ...meta } });
}

function classifySimplify(step: Step, v: number | null): string {
  const m = step.meta;
  if (v === null || m.num === null || m.den === null) return E_UNCLASSIFIED;
  const whole = step.kind === "simplify_num" ? m.num : m.den;
  return v > 0 && whole % v === 0 ? "E_FRAC_SIMPLIFY" : E_UNCLASSIFIED;
}

/** a/b compared with c/d (positive denominators): sign of a/b - c/d. */
const cmp = (a: number, b: number, c: number, d: number) => Math.sign(a * d - c * b);

function lowestEquals(fv: Prior, i: number, num: number, den: number): boolean {
  const a = asInt(fv[i]), b = asInt(fv[i + 1]);
  return a !== null && b !== null && b > 0 && gcd(a, b) === 1 && a * den === num * b;
}

function proper(rng: () => number, dMax = 12): [number, number] {
  const d = randint(rng, 2, dMax);
  return [randint(rng, 1, d - 1), d];
}

function parseFractions(text: string, ops: string): [number, number, string, number, number] | null {
  const m = new RegExp(`^\\s*(\\d+)\\s*/\\s*(\\d+)\\s*([${ops}])\\s*(\\d+)\\s*/\\s*(\\d+)\\s*$`).exec(text);
  return m ? [parseInt(m[1], 10), parseInt(m[2], 10), m[3], parseInt(m[4], 10), parseInt(m[5], 10)] : null;
}

const optional = (v: number | null, fallback: number | null) => (v !== null ? v : fallback);

export const fractionAddSub: Procedure = {
  id: "fraction_addsub",
  name: "Adding and subtracting fractions",
  wholeSkill: "frac_addsub",

  validOperands(ops) {
    if (ops.length !== 5) return false;
    const [n1, d1, n2, d2, op] = ops;
    if (![0, 1].includes(op) || !(d1 >= 2 && d1 <= 12 && d2 >= 2 && d2 <= 12 && n1 >= 1 && n1 < d1 && n2 >= 1 && n2 < d2)) return false;
    return op === 0 || cmp(n1, d1, n2, d2) > 0;
  },

  randomOperands(rng) {
    for (;;) {
      const op = randint(rng, 0, 1);
      let [n1, d1] = proper(rng), [n2, d2] = proper(rng);
      if (op === 1 && cmp(n1, d1, n2, d2) < 0) [n1, d1, n2, d2] = [n2, d2, n1, d1];
      if (this.validOperands([n1, d1, n2, d2, op])) return [n1, d1, n2, d2, op];
    }
  },

  accepts(step, value, expected) {
    if (step.kind === "common_den" && expected !== null) {
      const v = asInt(value);
      const [d1, d2] = step.meta.dens;
      return v !== null && v > 0 && v <= 144 && v % d1 === 0 && v % d2 === 0;
    }
    return same(value, expected);
  },

  expectedSteps(p: Problem, prior?: Prior): Step[] {
    const [n1, d1, n2, d2, op] = p.operands;
    let D: number | null = lcm(d1, d2);
    const steps: Step[] = [{ index: 0, kind: "common_den", skill: "frac_common_den", expected: String(D), meta: { dens: [d1, d2] } }];
    if (prior !== undefined) {
      const w = asInt(prior[0]);
      if (w === null) D = lcm(d1, d2);
      else if (this.accepts!(steps[0], prior[0], String(D))) D = w;
      else D = null;
    }
    const c1 = D ? (n1 * D) / d1 : null;
    const c2 = D ? (n2 * D) / d2 : null;
    steps.push({ index: 1, kind: "convert_num1", skill: "frac_equiv", expected: c1 === null ? null : String(c1),
      meta: { n: n1, d: d1, D, factors: D ? [n1, D / d1] : null } });
    steps.push({ index: 2, kind: "convert_num2", skill: "frac_equiv", expected: c2 === null ? null : String(c2),
      meta: { n: n2, d: d2, D, factors: D ? [n2, D / d2] : null } });
    let u1 = c1, u2 = c2;
    if (prior !== undefined) {
      u1 = optional(asInt(prior[1]), c1);
      u2 = optional(asInt(prior[2]), c2);
    }
    let N: number | null = null;
    if (u1 !== null && u2 !== null) {
      N = op === 0 ? u1 + u2 : u1 - u2;
      if (N <= 0) N = null;
    }
    steps.push({ index: 3, kind: "combine_num", skill: "frac_addsub_like", expected: N === null ? null : String(N), meta: { u: [u1, u2], op } });
    steps.push({ index: 4, kind: "result_den", skill: "frac_addsub_like", expected: D === null ? null : String(D), meta: { D, dens: [d1, d2] } });
    let num = N, den = D;
    if (prior !== undefined) {
      num = optional(asInt(prior[3]), N);
      den = optional(asInt(prior[4]), D);
    }
    simplifySteps(steps, num, den, prior);
    return steps;
  },

  classify(step, value, p, prior) {
    const v = asInt(value);
    const g = this.expectedSteps(p, prior)[step.index];
    const m = g.meta;
    const [, d1, , d2, op] = p.operands;
    if (v === null) return E_UNCLASSIFIED;
    if (step.kind === "common_den") return v === d1 + d2 ? "E_FRAC_ADD_DEN" : "E_FRAC_COMMON_DEN";
    if (step.kind === "convert_num1" || step.kind === "convert_num2") {
      if (m.D === null) return E_UNCLASSIFIED;
      if (v === m.n || v === m.n + (m.D - m.d)) return "E_FRAC_EQUIV";
      if (plausibleProducts(m.factors[0], m.factors[1]).has(v)) return "E_MULT_FACT";
      return E_UNCLASSIFIED;
    }
    if (step.kind === "combine_num") {
      const [u1, u2] = m.u;
      const exp = asInt(g.expected);
      const other = u1 === null || u2 === null ? null : op === 0 ? u1 - u2 : u1 + u2;
      if ((exp !== null && Math.abs(v - exp) <= 2) || (other !== null && v === other)) return "E_FRAC_COMBINE";
      return E_UNCLASSIFIED;
    }
    if (step.kind === "result_den") {
      if (m.D !== null && (v === 2 * m.D || v === d1 + d2)) return "E_FRAC_ADD_DEN";
      return E_UNCLASSIFIED;
    }
    return classifySimplify(g, v);
  },

  finalCorrect(p, fv) {
    const [n1, d1, n2, d2, op] = p.operands;
    const den = d1 * d2;
    const num = op === 0 ? n1 * d2 + n2 * d1 : n1 * d2 - n2 * d1;
    return lowestEquals(fv, 5, num, den);
  },

  layout(p): Layout {
    const [n1, d1, n2, d2, op] = p.operands;
    const sign = op === 0 ? "+" : "−";
    const cells: Layout["cells"] = [
      { r: 0, c: 0, text: String(n1) }, { r: 2, c: 0, text: String(d1) },
      { r: 1, c: 1, text: sign, role: "op" },
      { r: 0, c: 2, text: String(n2) }, { r: 2, c: 2, text: String(d2) },
      { r: 1, c: 3, text: "=", role: "op" },
      { r: 0, c: 4, step: 1, w: 1 }, { r: 2, c: 4, step: 0, w: 1 },
      { r: 1, c: 5, text: sign, role: "op" },
      { r: 0, c: 6, step: 2, w: 1 }, { r: 2, c: 6, text: "″", role: "label" },
      { r: 1, c: 7, text: "=", role: "op" },
      { r: 0, c: 8, step: 3, w: 1 }, { r: 2, c: 8, step: 4, w: 1 },
      { r: 1, c: 9, text: "=", role: "op" },
      { r: 0, c: 10, step: 5, w: 1 }, { r: 2, c: 10, step: 6, w: 1 },
    ];
    return { rows: 3, cols: 11, cells, lines: [0, 2, 4, 6, 8, 10].map((c) => ({ type: "h", r: 1, c0: c, c1: c + 1 })) };
  },

  parseOperands(text) {
    const f = parseFractions(text, "+\\-−");
    return f ? [f[0], f[1], f[3], f[4], f[2] === "+" ? 0 : 1] : null;
  },

  describe(p) {
    const [n1, d1, n2, d2, op] = p.operands;
    return `Work out ${n1}/${d1} ${op === 0 ? "+" : "−"} ${n2}/${d2}. Choose a common denominator (bottom box first), rewrite both numerators, combine, then write the result in lowest terms.`;
  },
};

export const fractionMultiply: Procedure = {
  id: "fraction_multiply",
  name: "Multiplying fractions",
  wholeSkill: "frac_multiplication",

  validOperands(ops) {
    if (ops.length !== 4) return false;
    const [n1, d1, n2, d2] = ops;
    return d1 >= 2 && d1 <= 12 && d2 >= 2 && d2 <= 12 && n1 >= 1 && n1 < d1 && n2 >= 1 && n2 < d2;
  },

  randomOperands(rng) {
    const [n1, d1] = proper(rng, 10), [n2, d2] = proper(rng, 10);
    return [n1, d1, n2, d2];
  },

  expectedSteps(p: Problem, prior?: Prior): Step[] {
    const [n1, d1, n2, d2] = p.operands;
    const steps: Step[] = [
      { index: 0, kind: "mul_num", skill: "frac_mul", expected: String(n1 * n2), meta: { factors: [n1, n2], pair: [n1, n2] } },
      { index: 1, kind: "mul_den", skill: "frac_mul", expected: String(d1 * d2), meta: { factors: [d1, d2], pair: [d1, d2] } },
    ];
    let num = n1 * n2, den = d1 * d2;
    if (prior !== undefined) {
      num = optional(asInt(prior[0]), num)!;
      den = optional(asInt(prior[1]), den)!;
    }
    simplifySteps(steps, num, den, prior);
    return steps;
  },

  classify(step, value, p, prior) {
    const v = asInt(value);
    if (v === null) return E_UNCLASSIFIED;
    if (step.kind === "mul_num" || step.kind === "mul_den") {
      const [a, b] = step.meta.pair;
      if (v === a + b) return "E_FRAC_MUL_ADD";
      if (step.kind === "mul_den" && [lcm(a, b), a, b].includes(v) && v !== a * b) return "E_FRAC_MUL_DEN";
      if (plausibleProducts(a, b).has(v)) return "E_MULT_FACT";
      return E_UNCLASSIFIED;
    }
    return classifySimplify(this.expectedSteps(p, prior)[step.index], v);
  },

  finalCorrect(p, fv) {
    const [n1, d1, n2, d2] = p.operands;
    return lowestEquals(fv, 2, n1 * n2, d1 * d2);
  },

  layout(p): Layout {
    const [n1, d1, n2, d2] = p.operands;
    const cells: Layout["cells"] = [
      { r: 0, c: 0, text: String(n1) }, { r: 2, c: 0, text: String(d1) },
      { r: 1, c: 1, text: "×", role: "op" },
      { r: 0, c: 2, text: String(n2) }, { r: 2, c: 2, text: String(d2) },
      { r: 1, c: 3, text: "=", role: "op" },
      { r: 0, c: 4, step: 0, w: 1 }, { r: 2, c: 4, step: 1, w: 1 },
      { r: 1, c: 5, text: "=", role: "op" },
      { r: 0, c: 6, step: 2, w: 1 }, { r: 2, c: 6, step: 3, w: 1 },
    ];
    return { rows: 3, cols: 7, cells, lines: [0, 2, 4, 6].map((c) => ({ type: "h", r: 1, c0: c, c1: c + 1 })) };
  },

  parseOperands(text) {
    const f = parseFractions(text, "×x*");
    return f ? [f[0], f[1], f[3], f[4]] : null;
  },

  describe(p) {
    const [n1, d1, n2, d2] = p.operands;
    return `Work out ${n1}/${d1} × ${n2}/${d2}. Multiply the numerators and the denominators, then write the result in lowest terms.`;
  },
};
