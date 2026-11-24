// Registry and attempt judging (port of the Python importer's judge_attempt), so the
// screen and the live graph show what the importer will record.
import { Prior, Problem, Procedure, Step, accepts } from "./base";
import { addition } from "./addition";
import { decimals } from "./decimals";
import { fractionAddSub, fractionMultiply } from "./fractions";
import { longDivision } from "./division";
import { multiplication } from "./multiplication";
import { subtraction } from "./subtraction";

export * from "./base";

export const PROCEDURES: Record<string, Procedure> = {
  long_division: longDivision,
  subtraction,
  multiplication,
  addition,
  decimals,
  fraction_addsub: fractionAddSub,
  fraction_multiply: fractionMultiply,
};

export interface RawEntry {
  entry_id: string;
  step_index: number;
  value: string;
  at: string;
}

export interface JudgedEntry extends RawEntry {
  is_first: boolean;
  correct_abs: boolean;
  correct_given_prior: boolean | null;
  expected_given_prior: string | null;
  error_type: string | null;
}

export function judgeEntries(p: Problem, entries: RawEntry[]): { steps: Step[]; judged: JudgedEntry[]; finalCorrect: boolean } {
  const proc = PROCEDURES[p.procedure];
  const steps = proc.expectedSteps(p);
  const latest: Prior = {};
  const seen = new Set<number>();
  const judged: JudgedEntry[] = [];
  for (const e of entries) {
    const i = e.step_index;
    const value = String(e.value).trim();
    const prior: Prior = { ...latest };
    const gpStep = proc.expectedSteps(p, prior)[i];
    const gp = gpStep.expected;
    const correctGp = gp === null ? null : accepts(proc, gpStep, value, gp);
    judged.push({
      ...e, value,
      is_first: !seen.has(i),
      correct_abs: accepts(proc, steps[i], value, steps[i].expected),
      correct_given_prior: correctGp,
      expected_given_prior: gp,
      error_type: correctGp === false ? proc.classify(steps[i], value, p, prior) : null,
    });
    seen.add(i);
    latest[i] = value;
  }
  return { steps, judged, finalCorrect: proc.finalCorrect(p, latest) };
}
