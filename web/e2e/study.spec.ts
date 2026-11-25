// Study mode (?study=1): consent before anything is recorded, the fixed 27 problems with counterbalanced feedback,
// resume after a reload, the closing questions, and a downloadable session the Python importer accepts (CI).
import { expect, test } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "..", "test-results", "study-session.jsonl");

test("a whole study session", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/?study=1");
  await expect(page.locator("#consenttext")).toContainText("It records nothing outside this page.");
  await expect(page.locator(".graph")).toBeHidden();
  await expect(page.locator(".controls")).toBeHidden();
  await expect(page.locator("#grid")).toBeHidden();
  expect(await page.evaluate(() => localStorage.getItem("stepwise.study.v1"))).toBeNull();

  await page.fill("#code", "Anna");
  await page.click("#agree");
  await expect(page.locator("#consentmsg")).toContainText("code name");
  expect(await page.evaluate(() => localStorage.getItem("stepwise.study.v1"))).toBeNull();
  await page.fill("#code", "p02");
  await page.click("#agree");
  await expect(page.locator("#progress")).toContainText("Problem 1 of 27 (warm-up");

  for (let n = 0; n < 27; n++) {
    if (n === 5) {   // a reload in the middle resumes at the next problem
      await page.reload();
      await expect(page.locator("#progress")).toContainText(`Problem ${n + 1} of 27`);
    }
    await expect(page.locator("#progress")).toContainText(`Problem ${n + 1} of 27`);
    const boxes = page.locator("#grid input");
    const count = await boxes.count();
    for (let i = 0; i < count; i++) {
      await page.locator(`#grid input[data-step='${i}']`).fill("1");
      await page.locator(`#grid input[data-step='${i}']`).press("Enter");
    }
    await page.click("#finish");
    await page.click("#next");
  }
  await expect(page.locator("#closing")).toBeVisible();
  await page.check("input[name='aids'][value='No']");
  await page.click("#closingsave");
  await expect(page.locator("#studydone")).toBeVisible();

  mkdirSync(dirname(OUT), { recursive: true });
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#download")]);
  await download.saveAs(OUT);
  const evs = readFileSync(OUT, "utf-8").trim().split("\n").map((l) => JSON.parse(l));
  expect(evs[0]).toMatchObject({ type: "session_start", student: "p02" });
  expect(evs[1]).toMatchObject({ type: "consent", participant: "p02" });
  expect(evs.filter((e) => e.type === "session_start")).toHaveLength(2);   // the reload began a second one
  const starts = evs.filter((e) => e.type === "attempt_start");
  expect(starts).toHaveLength(27);
  expect(starts.map((e) => e.study_n)).toEqual([...Array(27).keys()]);
  expect(starts.slice(0, 3).every((e) => e.block === "warmup" && e.feedback === "step")).toBe(true);  // p02: order B
  expect(starts.slice(3, 15).every((e) => e.feedback === "step") && starts.slice(15).every((e) => e.feedback === "end")).toBe(true);
  expect(evs.filter((e) => e.type === "feedback_shown" && e.step_index !== null).length).toBeGreaterThan(50);
  expect(evs.find((e) => e.type === "closing").answers).toEqual({ written_arithmetic: null, aids: "No", interrupted: null });
  expect(evs.every((e) => e.student === undefined || e.student === "p02")).toBe(true);
});
