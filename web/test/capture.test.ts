import { describe, expect, it } from "vitest";
import { Capture, Ev, FORMAT, keysFromInput } from "../src/capture";

function rig() {
  let now = 1000;
  const log: Ev[] = [];
  const cap = new Capture(() => now, (e) => log.push(e),
    () => ({ student: "p01", input: "keyboard", viewport: "800x600", feedback: "step" }), () => "2026-11-25T10:00:00.000Z", "sess-1");
  return { cap, log, tick: (ms: number) => { now += ms; } };
}

describe("behaviour capture (event format 2)", () => {
  it("writes nothing for an untouched problem", () => {
    const { cap, log, tick } = rig();
    cap.attempt("a1", { type: "focus", step_index: 0 });
    tick(500);
    cap.visibility("hidden");
    expect(log).toEqual([]);
  });

  it("writes session_start first, then the held-back events after attempt_start, with t since the session began", () => {
    const { cap, log, tick } = rig();
    tick(200);
    cap.attempt("a1", { type: "focus", step_index: 0 });
    tick(300);
    cap.attempt("a1", { type: "key", step_index: 0, kind: "digit", value: "7" });
    tick(50);
    cap.visibility("hidden");
    tick(1000);
    cap.visibility("visible");
    cap.emit({ type: "attempt_start", attempt_id: "a1" });
    cap.started("a1");
    cap.emit({ type: "entry", attempt_id: "a1", t: cap.t() });
    expect(log.map((e) => e.type)).toEqual(["session_start", "visibility", "visibility", "attempt_start", "focus", "key", "entry"]);
    expect(log[0]).toMatchObject({ format: FORMAT, session_id: "sess-1", student: "p01", input: "keyboard", at: "2026-11-25T10:00:00.000Z", t: 0 });
    expect(log.slice(1).map((e) => e.t)).toEqual([550, 1550, undefined, 200, 500, 1550]);
    cap.attempt("a1", { type: "blur", step_index: 0 });
    expect(log.at(-1)).toMatchObject({ type: "blur", attempt_id: "a1", t: 1550 });
  });

  it("writes session_start again after the stored log is cleared, on the same clock", () => {
    const { cap, log, tick } = rig();
    cap.emit({ type: "attempt_start", attempt_id: "a1" });
    tick(5000);
    cap.reset();
    log.length = 0;
    cap.emit({ type: "attempt_start", attempt_id: "a2" });
    expect(log[0]).toMatchObject({ type: "session_start", t: 0 });
    expect(cap.t()).toBe(5000);
  });

  it("turns input events into digit and delete keys", () => {
    expect(keysFromInput("insertText", "7")).toEqual([{ kind: "digit", value: "7" }]);
    expect(keysFromInput("insertText", "x")).toEqual([]);
    expect(keysFromInput("insertText", ",")).toEqual([{ kind: "digit", value: "." }]);
    expect(keysFromInput("insertFromPaste", "1a2")).toEqual([{ kind: "digit", value: "1" }, { kind: "digit", value: "2" }]);
    expect(keysFromInput("deleteContentBackward", null)).toEqual([{ kind: "delete" }]);
    expect(keysFromInput("historyUndo", null)).toEqual([]);
  });
});
