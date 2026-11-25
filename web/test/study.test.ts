import { describe, expect, it } from "vitest";
import { CONSENT, order, participantNumber, plan, resume } from "../src/study";
import protocol from "../src/fixtures/study.json";

describe("study mode", () => {
  it("gives 3 warm-up and 24 main problems in the protocol's order, with counterbalanced feedback", () => {
    const a = plan("p01"), b = plan("p02");
    expect(a).toHaveLength(27);
    expect(a.slice(0, 3).map((x) => x.block)).toEqual(["warmup", "warmup", "warmup"]);
    expect(a.slice(3).map((x) => x.operands)).toEqual(protocol.main.map((p) => p.operands));
    expect([order("p01"), order("p02")]).toEqual(["A", "B"]);
    expect(a.slice(3, 15).every((x) => x.feedback === "end") && a.slice(15).every((x) => x.feedback === "step")).toBe(true);
    expect(b.slice(3, 15).every((x) => x.feedback === "step") && b.slice(15).every((x) => x.feedback === "end")).toBe(true);
    expect(a[0].feedback).toBe("end");
    expect(b[0].feedback).toBe("step");
  });

  it("accepts code names only", () => {
    expect(participantNumber("p03")).toBe(3);
    expect(participantNumber("Anna")).toBeNull();
    expect(participantNumber("p3")).toBeNull();
  });

  it("states the consent text of the brief", () => {
    expect(CONSENT).toContain("It records nothing outside this page.");
    expect(CONSENT).toContain("Results will be reported only as totals across participants.");
  });

  it("resumes after the last finished problem", () => {
    expect(resume([])).toBeNull();
    const evs = [{ type: "consent", participant: "p04" },
      { type: "attempt_start", attempt_id: "x", study_n: 0 }, { type: "attempt_end", attempt_id: "x" },
      { type: "attempt_start", attempt_id: "y", study_n: 1 }];
    expect(resume(evs)).toEqual({ code: "p04", next: 1 });
  });
});
