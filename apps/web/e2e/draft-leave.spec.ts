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
