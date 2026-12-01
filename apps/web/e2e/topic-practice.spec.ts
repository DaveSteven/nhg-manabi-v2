import { expect, isApi, login, test } from "./helpers";

test("topic practice: draft survives reload, answers stay sealed until final submit", async ({ page }) => {
  await login(page);

  // Payloads received before the final submit must not carry answers.
  const leaked: string[] = [];
  let submitted = false;
  page.on("response", async (r) => {
    if (submitted || !isApi(r.url())) return;
    const body = await r.text().catch(() => "");
    if (/correct_option_id|"explanations"/.test(body)) leaked.push(r.url());
  });

  await page.goto("/study/practice?subject=reading");
  // The radio itself is visually hidden; users pick the card.
  await page.getByRole("radiogroup", { name: "题型" }).getByText("中文读解").click();
  await expect(page.getByRole("radio", { name: /中文读解/ })).toBeChecked();
  await page.getByLabel(/^数量/).fill("2");
  await page.getByRole("radio", { name: /统一反馈/ }).check();
  await page.getByRole("button", { name: "开始练习" }).click();
  await expect(page).toHaveURL(/\/study\/practice\/[^/?]+$/);

  const firstOption = page.getByRole("radiogroup", { name: /题选项$/ }).first()
    .getByRole("radio").first();
  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/drafts") && r.request().method() === "PUT" && r.ok());
  await firstOption.check();
  await saved;

  await page.reload();
  await expect(firstOption).toBeChecked();

  await page.getByRole("button", { name: /^下一[组篇]$/ }).click();
  await page.getByRole("button", { name: "完成并提交练习" }).click();
  const confirm = page.getByRole("dialog", { name: "还有题目未作答" });
  await expect(confirm).toContainText("3");
  expect(leaked).toEqual([]);

  submitted = true;
  await confirm.getByRole("button", { name: /确认/ }).click();
  await expect(page).toHaveURL(/\/results$/);
  await expect(page.getByText(/解析：/).filter({ visible: true }).first()).toBeVisible();
});
