// Behaviour capture (event format 2; docs/briefs/STEPWISE_EXPERIMENTS_PROMPT.md section 3). Only events inside this tool:
// focus and blur of a box, digit and delete keys in a box, feedback shown, tab hidden or visible. No mouse paths,
// no free text, no network. `t` is monotonic milliseconds since this page's session started (performance.now()).

export const FORMAT = 2;
export type Ev = Record<string, unknown> & { type: string };

export interface SessionInfo {
  student: string;
  input: "keyboard" | "touch";
  viewport: string;
  feedback: string;
}

export class Capture {
  private readonly t0: number;
  private readonly at0: string;
  private opened = false; // session_start written to the log
  private sessionPending: Ev[] = []; // visibility changes before session_start
  private pending = new Map<string, Ev[]>(); // events of an attempt whose attempt_start is not written yet
  private live = new Set<string>();

  constructor(
    private readonly clock: () => number,
    private readonly write: (ev: Ev) => void,
    private readonly info: () => SessionInfo,
    wall: () => string,
    private readonly sessionId: string,
  ) {
    this.t0 = clock();
    this.at0 = wall();
  }

  /** Milliseconds since the session started. */
  t(): number {
    return Math.round(this.clock() - this.t0);
  }

  /** Write an event to the log, writing session_start first if this session has written nothing yet. */
  emit(ev: Ev): void {
    if (!this.opened) {
      this.opened = true;
      this.write({ type: "session_start", format: FORMAT, session_id: this.sessionId, ...this.info(), at: this.at0, t: 0 });
      for (const e of this.sessionPending) this.write(e);
      this.sessionPending = [];
    }
    this.write(ev);
  }

  /** An attempt's behaviour event; held back until that attempt's attempt_start is written (its first entry),
   *  so an untouched problem leaves nothing in the log. */
  attempt(attemptId: string, ev: Ev): void {
    const e = { ...ev, attempt_id: attemptId, t: this.t() };
    if (this.live.has(attemptId)) this.emit(e);
    else this.pending.set(attemptId, [...(this.pending.get(attemptId) ?? []), e]);
  }

  /** Call right after writing an attempt's attempt_start: its held-back events follow. */
  started(attemptId: string): void {
    this.live.add(attemptId);
    for (const e of this.pending.get(attemptId) ?? []) this.emit(e);
    this.pending.delete(attemptId);
  }

  visibility(state: "hidden" | "visible"): void {
    const e = { type: "visibility", state, t: this.t() };
    if (this.opened) this.emit(e);
    else this.sessionPending.push(e);
  }

  /** The stored log was cleared: the next event writes session_start again (same session clock). */
  reset(): void {
    this.opened = false;
    this.pending.clear();
    this.live.clear();
    this.sessionPending = [];
  }
}

/** Keys from an `input` event: one per inserted digit (or decimal point), one per deletion. */
export function keysFromInput(inputType: string, data: string | null): { kind: "digit" | "delete"; value?: string }[] {
  if (inputType.startsWith("delete")) return [{ kind: "delete" }];
  if (!inputType.startsWith("insert") || !data) return [];
  return [...data.replace(/,/g, ".")].filter((c) => /[0-9.]/.test(c)).map((c) => ({ kind: "digit" as const, value: c }));
}
