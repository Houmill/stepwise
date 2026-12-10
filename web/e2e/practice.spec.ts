// Scripted browser test: one long division with one replaced entry, then download the session.
import { expect, test } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const OUT = process.env.SESSION_OUT || resolve(here, "..", "test-results", "e2e-session.jsonl");

// 756 / 4 = 189 R 0: estimate, multiply, subtract, bring down ... remainder
const ANSWERS = ["1", "4", "3", "5", "8", "32", "3", "6", "9", "36", "0", "0"];

test("work a division, replace one entry, download the session", async ({ page }) => {
  // nothing leaves the device: every request goes to the page's own origin, and none at all once it has loaded
  const requests: string[] = [];
  page.on("request", (r) => { if (/^https?:/.test(r.url())) requests.push(r.url()); });
  await page.goto("/?procedure=long_division&operands=756,4&feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
  await page.waitForLoadState("networkidle");
  const origin = new URL(page.url()).origin;
  expect(requests.filter((u) => new URL(u).origin !== origin)).toEqual([]);
  const loaded = requests.length;
  await page.fill("#alias", "e2e-01");
  await page.click("#new");
  const box = (i: number) => page.locator(`#grid input[data-step='${i}']`);
  await expect(box(11)).toBeVisible();

  // steps 1-2 right, then the first subtraction written wrong (7 - 4 written as 2)
  for (const i of [0, 1]) {
    await box(i).fill(ANSWERS[i]);
    await box(i).press("Enter");
  }
  await box(2).fill("2");
  await box(2).press("Tab");
  // the graph shows the wrong entry and its error type
  await expect(page.locator("#graphview .entry.wrong")).toHaveCount(1);
  await expect(page.locator("#graphview .err text")).toHaveText(["E_SUB_BASIC"]);

  // the student goes back and replaces it, then finishes the problem
  await box(2).fill("3");
  await box(2).press("Enter");
  await expect(page.locator("#grid .box[data-step='2']")).toHaveClass(/changed/);
  await expect(page.locator("#graphview .edge.replaced")).toHaveCount(1);
  for (let i = 3; i < ANSWERS.length; i++) {
    await box(i).fill(ANSWERS[i]);
    await box(i).press("Enter");
  }
  await expect(page.locator("#graphview .entry")).toHaveCount(13);

  await page.click("#finish");
  await expect(page.locator("#result")).toHaveText(/Right answer/);
  await expect(page.locator("#grid .box.bad")).toHaveCount(0);
  await page.setViewportSize({ width: 1180, height: 860 });
  await page.screenshot({ path: resolve(dirname(OUT), "practice.png") });
  await page.locator("#graphview").screenshot({ path: resolve(dirname(OUT), "graph.png") });

  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  mkdirSync(dirname(OUT), { recursive: true });
  await download.saveAs(OUT);
  console.log(`session saved to ${OUT}`);
  expect(requests.slice(loaded)).toEqual([]);
  // event format 2: session_start first, behaviour events, and a session time on every entry
  const evs = readFileSync(OUT, "utf-8").trim().split("\n").map((l) => JSON.parse(l));
  expect(evs[0]).toMatchObject({ type: "session_start", format: 2, student: "e2e-01", input: "keyboard", feedback: "end" });
  const count = (t: string) => evs.filter((e) => e.type === t).length;
  expect(count("entry")).toBe(13);
  expect(count("key")).toBeGreaterThanOrEqual(15);   // 15 digits typed (wrong "2" and its fix included)
  expect(count("focus")).toBeGreaterThanOrEqual(12);
  expect(count("feedback_shown")).toBe(1);           // end feedback: once, for the whole problem
  expect(evs.filter((e) => e.type === "entry").every((e) => Number.isInteger(e.t) && e.t > 0)).toBe(true);
});

const SUBJECTS: { name: string; procedure: string; operands: string; answers: string[]; wrong: [number, string, string] }[] = [
  // 1/3 + 1/4 = 4/12 + 3/12 = 7/12; the result denominator first written as 24 (denominators added)
  { name: "fractions", procedure: "fraction_addsub", operands: "1/3 + 1/4", answers: ["12", "4", "3", "7", "12", "7", "12"], wrong: [4, "24", "E_FRAC_ADD_DEN"] },
  // 12.5 + 3.75: 12.50, columns 5, 2 carry 1, 6, 1, answer 16.25; the point first misplaced
  { name: "decimals", procedure: "decimals", operands: "12.5 + 3.75", answers: ["12.50", "5", "2", "1", "6", "1", "16.25"], wrong: [6, "162.5", "E_DEC_POINT"] },
  // 2/3 x 3/4 = 6/12 = 1/2; the simplified numerator first left as 6
  { name: "fraction multiply", procedure: "fraction_multiply", operands: "2/3 x 3/4", answers: ["6", "12", "1", "2"], wrong: [2, "6", "E_FRAC_SIMPLIFY"] },
  // 358 + 267 = 625; the tens column first written without its carry
  { name: "addition", procedure: "addition", operands: "358, 267", answers: ["5", "1", "2", "1", "6"], wrong: [2, "1", "E_ADD_CARRY"] },
];

for (const s of SUBJECTS) {
  test(`work ${s.name} with one wrong entry, then fix it`, async ({ page }) => {
    await page.goto(`/?procedure=${s.procedure}&operands=${encodeURIComponent(s.operands)}&feedback=end`);
    await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
    await page.click("#new");
    const box = (i: number) => page.locator(`#grid input[data-step='${i}']`);
    await expect(box(s.answers.length - 1)).toBeVisible();
    await expect(page.locator("#grid input")).toHaveCount(s.answers.length);
    const [wi, wv, werr] = s.wrong;
    // right up to the wrong entry; the student then notices it and replaces it before going on
    for (let i = 0; i < wi; i++) {
      await box(i).fill(s.answers[i]);
      await box(i).press("Enter");
    }
    await box(wi).fill(wv);
    await box(wi).press("Tab");
    await expect(page.locator("#graphview .err text")).toHaveText([werr]);
    await box(wi).fill(s.answers[wi]);
    await box(wi).press("Enter");
    await expect(page.locator("#graphview .edge.replaced")).toHaveCount(1);
    for (let i = wi + 1; i < s.answers.length; i++) {
      await box(i).fill(s.answers[i]);
      await box(i).press("Enter");
    }
    await page.click("#finish");
    await expect(page.locator("#result")).toHaveText(/Right answer/);
    await page.setViewportSize({ width: 1180, height: 860 });
    await page.screenshot({ path: resolve(dirname(OUT), `practice-${s.procedure}.png`) });
  });
}

test("clearing the session mid-problem leaves a file the importer accepts", async ({ page }) => {
  await page.goto("/?procedure=long_division&operands=756,4&feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
  await page.click("#new");
  const box = (i: number) => page.locator(`#grid input[data-step='${i}']`);
  for (const i of [0, 1]) {
    await box(i).fill(ANSWERS[i]);
    await box(i).press("Enter");
  }
  page.once("dialog", (d) => d.accept());
  await page.click("#clear");
  await expect(page.locator("#result")).toHaveText(/cleared/);
  // the student carries on: every entry from now on must belong to an attempt the file starts
  for (const i of [0, 1, 2]) {
    await box(i).fill(ANSWERS[i]);
    await box(i).press("Enter");
  }
  await page.click("#finish");
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  const events = readFileSync(await download.path(), "utf-8").trim().split("\n").map((l) => JSON.parse(l));
  const started = new Set(events.filter((e) => e.type === "attempt_start").map((e) => e.attempt_id));
  const entries = events.filter((e) => e.type === "entry");
  expect(entries).toHaveLength(3);
  expect(started.size).toBe(1);
  for (const e of entries) expect(started.has(e.attempt_id)).toBe(true);
});

test("boxes take only what a student means: digits, a decimal comma as a point, no silent cut", async ({ page }) => {
  await page.goto("/?procedure=subtraction&operands=503,178&feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
  await page.click("#new");
  const box = (i: number) => page.locator(`#grid input[data-step='${i}']`);
  // a stray letter is a typo, not an entry
  await box(0).pressSequentially("x4");
  await expect(box(0)).toHaveValue("4");
  // a remainder carried forward from an earlier mistake can have three digits; nothing is cut
  await box(1).pressSequentially("187");
  await expect(box(1)).toHaveValue("187");

  await page.selectOption("#procedure", "decimals");
  await page.fill("#operands", "8.59 + 3.1");
  await page.click("#new");
  await box(0).pressSequentially("3,10");
  await expect(box(0)).toHaveValue("3.10");
  await box(0).press("Enter");
  await expect(page.locator("#graphview .entry.wrong")).toHaveCount(0);
});

test("finishing with empty boxes says so instead of pointing at red boxes", async ({ page }) => {
  await page.goto("/?procedure=long_division&operands=756,4&feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
  await page.click("#new");
  const box = (i: number) => page.locator(`#grid input[data-step='${i}']`);
  for (const i of [0, 1]) {
    await box(i).fill(ANSWERS[i]);
    await box(i).press("Enter");
  }
  await page.click("#finish");
  await expect(page.locator("#grid .box.bad")).toHaveCount(0);
  await expect(page.locator("#grid .box.empty")).toHaveCount(10);
  await expect(page.locator("#result")).toHaveText("The answer is not right yet. 10 boxes were left empty (dashed outline).");
});

test("a pseudonym typed after the page loads names the problem already on screen", async ({ page }) => {
  await page.goto("/?procedure=nonsense&operands=756,4");
  await expect(page.locator("#grid input[data-step='0']")).toBeVisible(); // a bad link still shows a problem
  await page.fill("#alias", "late-01");
  const first = page.locator("#grid input[data-step='0']");
  await first.fill("1");
  await first.press("Enter");
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  const lines = readFileSync(await download.path(), "utf-8").trim().split("\n").map((l) => JSON.parse(l));
  const starts = lines.filter((e) => e.type === "attempt_start");
  expect(starts.length).toBe(1);
  expect(starts[0].student).toBe("late-01");
});
