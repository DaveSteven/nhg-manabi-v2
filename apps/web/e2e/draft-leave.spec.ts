import { expect, login, test } from "./helpers";
import type { Page } from "@playwright/test";

/** A choice must survive leaving the page inside the 800ms autosave delay. */
async function startTopicPractice(page: Page, feedback: RegExp) {
  await page.goto("/study/practice?subject=reading");
  await page.getByRole("radiogroup", { name: "题型" }).getByText("中文读解").click();
  await page.getByLabel(/^数量/).fill("2");
  await page.getByRole("radio", { name: feedback }).check();
  await page.getByRole("button", { name: "开始练习" }).click();
  await expect(page).toHaveURL(/\/study\/practice\/[^/?]+$/);
}

const options = (page: Page) => page.getByRole("radiogroup", { name: /题选项$/ })
  .first().getByRole("radio");

for (const mode of [/统一反馈/, /即时反馈/]) {
  test(`choice survives an immediate reload and an in-app leave (${mode.source})`, async ({ page }) => {
    await login(page);
    await startTopicPractice(page, mode);
    const url = page.url();

    await options(page).nth(1).check();
    await page.reload();
    await expect(options(page).nth(1)).toBeChecked();

    // change it and leave through a link inside the app, then come back
    await options(page).nth(2).check();
    await page.getByRole("navigation", { name: "面包屑" })
      .getByRole("link", { name: "专项练习" }).click();
    await expect(page).toHaveURL(/\/study\/practice$/);
    await page.goBack();
    await expect(page).toHaveURL(url);
    await expect(options(page).nth(2)).toBeChecked();
    await page.reload();
    await expect(options(page).nth(2)).toBeChecked();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
}

test("a stale tab saves its latest choice without asking the user", async ({ page, context }) => {
  await login(page);
  await startTopicPractice(page, /统一反馈/);
  const stale = await context.newPage();
  await stale.goto(page.url());
  await expect(options(stale).first()).toBeVisible();

  const saved = (p: Page) => p.waitForResponse(
    (r) => r.url().endsWith("/drafts") && r.request().method() === "PUT" && r.ok());
  const first = saved(page);
  await options(page).nth(0).check();
  await first;

  // the second tab still believes no draft exists
  const second = saved(stale);
  await options(stale).nth(2).check();
  await second;
  await expect(stale.getByRole("dialog")).toHaveCount(0);
  await page.reload();
  await expect(options(page).nth(2)).toBeChecked();
});

test("a replaced practice turns read-only instead of raising a conflict", async ({ page, context }) => {
  await login(page);
  await startTopicPractice(page, /统一反馈/);
  await expect(options(page).first()).toBeVisible();
  const other = await context.newPage();
  await other.goto("/study");
  await startTopicPractice(other, /统一反馈/);

  await options(page).nth(1).check();
  await expect(page.getByText("这次练习已被新的专项练习取代")).toBeVisible();
  await expect(options(page).nth(1)).toBeDisabled();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
