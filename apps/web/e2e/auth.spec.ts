import { expect, submitLogin, test } from "./helpers";

test("guest is sent to login and returns to the requested page", async ({ page }) => {
  await page.goto("/study/practice");
  await expect(page).toHaveURL(/\/login$/);
  await submitLogin(page, test.info().project.name);
  await expect(page).toHaveURL(/\/study\/practice$/);
  await expect(page.getByRole("heading", { level: 1, name: "专项练习" })).toBeVisible();
});

test("guest can browse the exam catalog", async ({ page }) => {
  await page.goto("/study/exams");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page).toHaveURL(/\/study\/exams$/);
});
