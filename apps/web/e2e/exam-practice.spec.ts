import { EXAM_ID, expect, login, test } from "./helpers";

test("quick practice: explanation appears only after submitting the unit", async ({ page }) => {
  await login(page);
  await page.goto(`/study/exams/${EXAM_ID}`);
  await page.getByRole("tab", { name: /読解|读解/ }).click();
  await page.getByRole("button", { name: /問題11/ }).click();
  await page.getByRole("button", { name: /^练习 問題11-1/ }).click();
  await expect(page).toHaveURL(/\/study\/practice\/[^/?]+$/);

  const groups = page.getByRole("radiogroup", { name: /题选项$/ });
  // A passage unit shows one question at a time (ADR-0018 side panel).
  await groups.first().getByRole("radio").first().check();
  await page.getByRole("button", { name: "下一小题" }).click();
  await expect(page.getByRole("radiogroup", { name: "第 52 题选项" })).toBeVisible();
  await groups.filter({ visible: true }).getByRole("radio").first().check();
  await expect(page.getByText(/解析：/)).toHaveCount(0);

  await page.getByRole("button", { name: /^提交/ }).click();
  await expect(page.getByText(/解析：/).filter({ visible: true }).first()).toBeVisible();
  await expect(groups.filter({ visible: true }).getByRole("radio").first()).toBeDisabled();
  // Every submitted question names its correct option, right or wrong.
  await expect(page.getByText("正确答案").filter({ visible: true }).first()).toBeVisible();
  await expect(page.getByText("正确答案")).toHaveCount(2);
  await expect(page.getByText("你的答案")).toHaveCount(2);
  // Fully answered: no "unanswered" confirmation was needed.
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("listening: audio loads and transcript stays closed before submit", async ({ page }) => {
  await login(page);
  await page.goto(`/study/exams/${EXAM_ID}`);
  await page.getByRole("tab", { name: /聴解|听力/ }).click();
  await page.getByRole("button", { name: /課題1/ }).click();
  await page.getByRole("button", { name: /^练习 課題1-1/ }).click();

  await expect(page.getByRole("region", { name: "音频播放器" })).toBeVisible();
  await expect.poll(() => page.evaluate(
    () => document.querySelector("audio")?.readyState ?? 0)).toBeGreaterThan(0);
  await expect(page.getByText("もしもし")).toHaveCount(0);
});
