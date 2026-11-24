// Scripted browser test: one long division with one replaced entry, then download the session.
import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const OUT = process.env.SESSION_OUT || resolve(here, "..", "test-results", "e2e-session.jsonl");

// 756 / 4 = 189 R 0: estimate, multiply, subtract, bring down ... remainder
const ANSWERS = ["1", "4", "3", "5", "8", "32", "3", "6", "9", "36", "0", "0"];

test("work a division, replace one entry, download the session", async ({ page }) => {
  await page.goto("/?procedure=long_division&operands=756,4&feedback=end");
  await expect(page.locator("body")).toHaveAttribute("data-graph", "ready");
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
});
