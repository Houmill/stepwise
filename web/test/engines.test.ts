// The TypeScript step engines agree with the Python ones on shared fixtures
// (exported by `python -m stepwise export-web-fixtures`).
import { describe, expect, it } from "vitest";
import fixtures from "../src/fixtures/engine_fixtures.json";
import { PROCEDURES, judgeEntries } from "../src/engine";

type Fx = (typeof fixtures)["procedures"]["long_division"][number];

for (const [pid, items] of Object.entries(fixtures.procedures) as [string, Fx[]][]) {
  describe(pid, () => {
    const proc = PROCEDURES[pid];
    it("has fixtures", () => expect(items.length).toBeGreaterThanOrEqual(40));
    items.forEach((fx, k) => {
      const p = { procedure: pid, operands: fx.operands };
      it(`${k}: ${fx.operands.join(" , ")} steps and layout`, () => {
        expect(proc.validOperands(fx.operands)).toBe(true);
        expect(proc.expectedSteps(p).map((s) => ({ kind: s.kind, skill: s.skill, expected: s.expected }))).toEqual(fx.steps);
        expect(proc.layout(p)).toEqual(fx.layout);
      });
      it(`${k}: ${fx.operands.join(" , ")} judged entries`, () => {
        const { judged, finalCorrect } = judgeEntries(p, fx.entries);
        const pick = (e: any) => ({
          entry_id: e.entry_id, is_first: e.is_first, correct_abs: e.correct_abs,
          correct_given_prior: e.correct_given_prior, expected_given_prior: e.expected_given_prior,
          error_type: e.error_type,
        });
        expect(judged.map(pick)).toEqual(fx.entries.map(pick));
        expect(finalCorrect).toBe(fx.final_correct);
      });
    });
  });
}
