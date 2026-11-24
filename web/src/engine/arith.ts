// Port of src/stepwise/procedures/_arith.py
import { digitsOf, fdiv } from "./base";

export function needsRegroup(a: number, b: number): boolean {
  const da = digitsOf(a), db = digitsOf(b);
  for (let i = 0; i < da.length; i++) {
    const bot = i < db.length ? db[i] : 0;
    if (da[i] < bot) return true;
  }
  return false;
}

export function borrowColumns(a: number, b: number): Set<number> {
  const da = digitsOf(a), db = digitsOf(b);
  const eff = da.slice();
  const involved = new Set<number>();
  for (let c = 0; c < da.length; c++) {
    const bot = c < db.length ? db[c] : 0;
    if (eff[c] < bot) {
      let j = c + 1;
      while (j < eff.length && eff[j] === 0) j++;
      if (j >= eff.length) break;
      eff[j] -= 1;
      for (let k = j - 1; k > c; k--) eff[k] = 9;
      for (let k = c; k <= j; k++) involved.add(k);
      eff[c] += 10;
    }
  }
  return involved;
}

function joinDigits(out: number[]): number {
  return parseInt(out.slice().reverse().map(String).join(""), 10);
}

export function smallerFromLarger(a: number, b: number): number {
  const da = digitsOf(a), db = digitsOf(b);
  return joinDigits(da.map((x, i) => Math.abs(x - (i < db.length ? db[i] : 0))));
}

export function borrowNoDecrement(a: number, b: number): number {
  const da = digitsOf(a), db = digitsOf(b);
  return joinDigits(da.map((x, i) => {
    const bot = i < db.length ? db[i] : 0;
    return ((x < bot ? x + 10 : x) - bot) % 10;
  }));
}

export function digitDiffColumns(x: number, y: number): number[] | null {
  const dx = digitsOf(x), dy = digitsOf(y);
  if (Math.abs(dx.length - dy.length) > 1) return null;
  const n = Math.max(dx.length, dy.length);
  while (dx.length < n) dx.push(0);
  while (dy.length < n) dy.push(0);
  const out: number[] = [];
  for (let i = 0; i < n; i++) if (dx[i] !== dy[i]) out.push(i);
  return out;
}

export function classifySubtraction(a: number, b: number, value: number): "regroup" | "basic" | null {
  const expected = a - b;
  if (a < b) return null;
  if (needsRegroup(a, b)) {
    if (value === smallerFromLarger(a, b) || value === borrowNoDecrement(a, b)) return "regroup";
    const cols = digitDiffColumns(value, expected);
    const inv = borrowColumns(a, b);
    if (cols && cols.length > 0 && cols.every((c) => inv.has(c))) return "regroup";
  }
  const cols = digitDiffColumns(value, expected);
  if (cols !== null && cols.length === 1) {
    const c = cols[0];
    const dv = digitsOf(value).concat(Array(10).fill(0));
    const de = digitsOf(expected).concat(Array(10).fill(0));
    if (Math.abs(dv[c] - de[c]) <= 2) return "basic";
  }
  return null;
}

export function plausibleProducts(q: number, d: number): Set<number> {
  const t = q * d;
  const out = new Set<number>();
  for (const a of [q - 1, q, q + 1]) for (const b of [d - 1, d, d + 1]) if (a >= 0 && b >= 0) out.add(a * b);
  for (const delta of [1, 2, 10]) {
    out.add(t + delta);
    if (t - delta >= 0) out.add(t - delta);
  }
  if (t >= 10) out.add(parseInt(String(t).split("").reverse().join(""), 10));
  out.delete(t);
  return out;
}

export { fdiv };
