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

export function norm(value: string | null | undefined): string {
  if (value === null || value === undefined) return "";
  const v = String(value).trim();
  return /^[0-9]+$/.test(v) ? String(parseInt(v, 10)) : v;
}

export function same(a: string | null | undefined, b: string | null | undefined): boolean {
  return a !== null && a !== undefined && b !== null && b !== undefined && norm(a) === norm(b);
}

export const fdiv = (a: number, b: number) => Math.floor(a / b);

export function randint(rng: () => number, lo: number, hi: number): number {
  return lo + Math.floor(rng() * (hi - lo + 1));
}

export function choice<T>(rng: () => number, xs: T[]): T {
  return xs[Math.floor(rng() * xs.length)];
}
