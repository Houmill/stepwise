// Port of src/stepwise/procedures/base.py (types and helpers). Used for on-screen
// feedback and the live graph only; the Python importer is the judge of record.

export type Meta = Record<string, any>;

export interface Step {
  index: number;
  kind: string;
  skill: string;
  expected: string | null;
  meta: Meta;
}

export interface Problem {
  procedure: string;
  operands: number[];
}

export interface Cell {
  r: number;
  c: number;
  text?: string;
  step?: number;
  w?: number;
  role?: string;
  prefix?: string;
}

export interface Layout {
  rows: number;
  cols: number;
  cells: Cell[];
  lines: { type: string; r: number; c0: number; c1: number }[];
}

export type Prior = Record<number, string>;

export interface Procedure {
  id: string;
  name: string;
  wholeSkill: string;
  validOperands(ops: number[]): boolean;
  randomOperands(rng: () => number): number[];
  expectedSteps(p: Problem, prior?: Prior): Step[];
  classify(step: Step, value: string, p: Problem, prior: Prior): string;
  finalCorrect(p: Problem, finalValues: Prior): boolean;
  layout(p: Problem): Layout;
  /** Whether a typed value is right where `expected` is expected (default: the same value). */
  accepts?(step: Step, value: string | null, expected: string | null): boolean;
  /** Operands from what the student typed in the problem box, e.g. "12.5 + 3.75" (default: two whole numbers). */
  parseOperands?(text: string): number[] | null;
  /** One-line instruction shown above the grid. */
  describe?(p: Problem): string;
}

export const E_UNCLASSIFIED = "E_UNCLASSIFIED";

export function asInt(value: string | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  const v = String(value).trim();
  if (!v || !/^[0-9]+$/.test(v) || v.length > 9) return null;
  return parseInt(v, 10);
}

/** Digits of n, ones first. */
export function digitsOf(n: number): number[] {
  return String(n).split("").reverse().map((c) => parseInt(c, 10));
}

export function fromDigits(ds: number[]): number {
  return parseInt(ds.slice().reverse().map(String).join(""), 10);
}

const DECIMAL = /^([0-9]*)\.([0-9]*)$/;

/** Port of base.norm: strip spaces and leading zeros; a decimal also loses trailing zeros after the point. */
export function norm(value: string | null | undefined): string {
  if (value === null || value === undefined) return "";
  const v = String(value).trim();
  if (/^[0-9]+$/.test(v)) return String(parseInt(v, 10));
  const m = DECIMAL.exec(v);
  if (m && (m[1] || m[2])) {
    const whole = String(parseInt(m[1] || "0", 10));
    const frac = m[2].replace(/0+$/, "");
    return frac ? `${whole}.${frac}` : whole;
  }
  return v;
}

/** Port of base.joined_digits: the number a row of boxes spells ('07' is 7; an empty or non-numeric box is '?'). */
export function joinedDigits(values: (string | null | undefined)[]): string {
  return values.map((v) => (asInt(v) !== null ? norm(v) : "?")).join("");
}

export function same(a: string | null | undefined, b: string | null | undefined): boolean {
  return a !== null && a !== undefined && b !== null && b !== undefined && norm(a) === norm(b);
}

export const fdiv = (a: number, b: number) => Math.floor(a / b);

export function gcd(a: number, b: number): number {
  a = Math.abs(a); b = Math.abs(b);
  while (b) [a, b] = [b, a % b];
  return a;
}

export const lcm = (a: number, b: number) => (a * b) / gcd(a, b);

export function accepts(proc: Procedure, step: Step, value: string | null, expected: string | null): boolean {
  return proc.accepts ? proc.accepts(step, value, expected) : same(value, expected);
}

export function randint(rng: () => number, lo: number, hi: number): number {
  return lo + Math.floor(rng() * (hi - lo + 1));
}

export function choice<T>(rng: () => number, xs: T[]): T {
  return xs[Math.floor(rng() * xs.length)];
}
