import { EXAM_ID, expect, expectNoHorizontalOverflow, login, test } from "./helpers";

const PAGES = [
  "/study",
  "/study/practice",
  "/study/exams",
  `/study/exams/${EXAM_ID}`,
  "/study/supplementary",
  "/study/dialogue",
  "/study/learning",
  "/study/account",
];

test("main study pages render without horizontal overflow", async ({ page }) => {
  await login(page);
  for (const path of PAGES) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expectNoHorizontalOverflow(page);
  }
});

test("dialogue furigana switch hides and restores readings", async ({ page }) => {
  await login(page);
  await page.goto("/study/dialogue");
  await page.getByRole("list", { name: "会话列表" }).getByRole("link").first().click();
  const readings = page.locator("rt");
  // N2 material starts without readings (ADR-0033 level default).
  const toggle = page.getByRole("switch", { name: /振り仮名/ });
  await expect(toggle).not.toBeChecked();
  await expect(readings).toHaveCount(0);
  await toggle.check();
  await expect(readings.first()).toBeAttached();
  await page.reload();
  await expect(toggle).toBeChecked(); // remembered in this browser
  await toggle.uncheck();
  await expect(readings).toHaveCount(0);
});
