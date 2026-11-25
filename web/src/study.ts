// Study mode (?study=1): the pilot session protocol of STEPWISE_EXPERIMENTS_PROMPT.md sections 5 and 8.
// The problems come from src/stepwise/study.py (fixed seed), written to fixtures/study.json.
import protocol from "./fixtures/study.json";

export const CONSENT =
  "This is a small study of how people work through written arithmetic. The tool records what you type in each box, " +
  "what you delete or change, when you see right or wrong feedback, when you leave the tab, and the timing of each of " +
  "these. It records nothing outside this page. You take part under a code name; your real name is not stored. Your " +
  "data stays on this device until you choose to hand over the file. You can stop at any time, and you can ask for " +
  "your file to be deleted afterwards. Results will be reported only as totals across participants.";
export const CONSENT_VERSION = "2026-11-25";

export interface StudyItem {
  n: number; // position in the session, 0-based
  block: "warmup" | "main";
  index: number; // within the block
  procedure: string;
  operands: number[];
  feedback: "end" | "step";
}

/** The participant number from a code name such as p03; null if the code is not of that form. */
export function participantNumber(code: string): number | null {
  const m = /^p(\d{2,3})$/.exec(code.trim());
  return m ? parseInt(m[1], 10) : null;
}

/** Odd participant numbers get order A (end feedback first), even ones order B. */
export function order(code: string): "A" | "B" {
  return (participantNumber(code) ?? 1) % 2 === 1 ? "A" : "B";
}

export function plan(code: string): StudyItem[] {
  const [first, second] = protocol.orders[order(code)] as ("end" | "step")[];
  const warm = protocol.warmup.map((p, i) => ({ block: "warmup" as const, index: i, feedback: first, ...p }));
  const main = protocol.main.map((p, i) => ({ block: "main" as const, index: i, feedback: i < 12 ? first : second, ...p }));
  return [...warm, ...main].map((x, n) => ({ n, ...x }));
}

export const CLOSING: { id: string; question: string; options: string[] }[] = [
  { id: "written_arithmetic", question: "How often do you do written arithmetic by hand?",
    options: ["Most weeks", "A few times a year", "Hardly ever"] },
  { id: "aids", question: "Did you use paper or a calculator alongside? (You were asked not to; an honest answer helps.)",
    options: ["No", "Paper", "Calculator", "Both"] },
  { id: "interrupted", question: "Did anything interrupt you during the session?",
    options: ["No", "Briefly", "Yes, for a while"] },
];

/** Where a stored study session stands: its participant and the next problem to give (after a reload). */
export function resume(events: Record<string, unknown>[]): { code: string; next: number } | null {
  const consent = events.find((e) => e.type === "consent");
  if (!consent) return null;
  const started = new Map<string, number>();
  let next = 0;
  for (const e of events) {
    if (e.type === "attempt_start" && typeof e.study_n === "number") started.set(e.attempt_id as string, e.study_n);
    if (e.type === "attempt_end" && started.has(e.attempt_id as string)) next = Math.max(next, started.get(e.attempt_id as string)! + 1);
  }
  return { code: consent.participant as string, next };
}
