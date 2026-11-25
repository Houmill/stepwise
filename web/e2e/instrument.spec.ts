// Experiment 0 (instrumentation): scripted runs with known delays, on keyboard and on emulated touch.
// Not part of the normal e2e run: `npm run instrument` (INSTRUMENT=1). Writes, per input method, the downloaded
// session and the driver's own timings to test-results/; `python -m eval.instrumentation` compares them.
import { expect, test, Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "test-results");
const PROCEDURES = ["long_division", "subtraction", "multiplication", "addition", "decimals", "fraction_addsub", "fraction_multiply"];
const THINK = [150, 400, 800];   // scripted wait between focusing a box and the first key (ms)
const KEY_GAP = 100;             // scripted wait between keys (ms)
const AWAY = 1000;               // scripted hidden-tab time on step 1 of each procedure's first problem (ms)

interface StepRecord { procedure: string; problem: number; feedback: string; step: number; focus: number; keys: number[];
  commit: number; away: number; edited: boolean }

async function hideTab(page: Page, hidden: boolean) {
  // Headless Chromium keeps the page visible, so the change of visibility is emulated in the page.
  await page.evaluate((h) => {
    Object.defineProperty(document, "hidden", { value: h, configurable: true });
    Object.defineProperty(document, "visibilityState", { value: h ? "hidden" : "visible", configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
}

async function run(page: Page, input: "keyboard" | "touch", problemsPerProcedure: number) {
  const records: StepRecord[] = [];
  const t0 = performance.now();
  const now = () => performance.now() - t0;
  await page.goto("/?feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
  await page.fill("#alias", `instr-${input}`);
  let n = 0;
  for (const procedure of PROCEDURES) {
    for (let p = 0; p < problemsPerProcedure; p++) {
      const feedback = p % 2 === 0 ? "end" : "step";
      await page.selectOption("#procedure", procedure);
      await page.selectOption("#feedback", feedback);
      await page.fill("#operands", "");
      await page.click("#new");
      const boxes = await page.locator("#grid input").count();
      for (let i = 0; i < boxes; i++) {
        const box = page.locator(`#grid input[data-step='${i}']`);
        const rec: StepRecord = { procedure, problem: n, feedback, step: i, focus: 0, keys: [], commit: 0, away: 0, edited: false };
        rec.focus = now();
        if (input === "touch") await box.tap(); else await box.click();
        const think = THINK[(n + i) % THINK.length];
        if (p === 0 && i === 1) {
          await page.waitForTimeout(100);
          const h0 = now();
          await hideTab(page, true);
          await page.waitForTimeout(AWAY);
          await hideTab(page, false);
          rec.away = now() - h0;
          await page.waitForTimeout(Math.max(0, think - 100));
        } else await page.waitForTimeout(think);
        const edited = i % 4 === 3;
        const keys = edited ? ["4", "Backspace", "7"] : ["4", "7"];
        for (let k = 0; k < keys.length; k++) {
          if (k) await page.waitForTimeout(KEY_GAP);
          rec.keys.push(now());
          if (keys[k] === "Backspace") await page.keyboard.press("Backspace"); else await page.keyboard.type(keys[k]);
        }
        rec.edited = edited;
        await page.waitForTimeout(KEY_GAP);
        rec.commit = now();
        await page.keyboard.press("Enter");
        records.push(rec);
      }
      await page.click("#finish");
      n++;
    }
  }
  mkdirSync(OUT, { recursive: true });
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  await download.saveAs(resolve(OUT, `instrument-${input}.jsonl`));
  writeFileSync(resolve(OUT, `instrument-${input}.json`), JSON.stringify({ input, think: THINK, key_gap: KEY_GAP, away: AWAY, records }, null, 1));
}

test.describe("instrumentation", () => {
  test.skip(!process.env.INSTRUMENT, "run with npm run instrument");
  test.setTimeout(600_000);
  test("keyboard", async ({ page }) => run(page, "keyboard", 2));
  test.describe("touch", () => {
    test.use({ hasTouch: true, isMobile: true, viewport: { width: 820, height: 1180 } });
    test("emulated touch", async ({ page }) => run(page, "touch", 2));
  });
});
