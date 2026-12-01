import { expect, test as base, type Page } from "@playwright/test";

/** Synthetic exam seeded by scripts/e2e_seed_n2.py (not real content). */
export const EXAM_ID = "JLPTGO-N2-E2E-EX";
const PASSWORD = "e2e-local-password";

/** Every test fails on an uncaught page error or an API 5xx. */
export const test = base.extend<{ guard: void }>({
  guard: [async ({ page }, use) => {
    const problems: string[] = [];
    page.on("pageerror", (e) => problems.push(`pageerror: ${e.message}`));
    page.on("response", (r) => {
      if (isApi(r.url()) && r.status() >= 500) {
        problems.push(`${r.status()} ${r.url()}`);
      }
    });
    await use();
    expect(problems).toEqual([]);
  }, { auto: true }],
});

export { expect };

/** Backend calls only: the dev server also serves sources under /app/api/. */
export const isApi = (url: string) => new URL(url).pathname.startsWith("/api/");

export async function submitLogin(page: Page, user: string) {
  await page.getByLabel("邮箱或用户名").fill(`${user}@e2e.example.com`);
  await page.getByLabel("密码", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "登录" }).click();
}

export async function login(page: Page) {
  await page.goto("/login");
  await submitLogin(page, base.info().project.name);
  await expect(page).toHaveURL(/\/study$/);
  // The account's level preference drives the topic page.
  await page.evaluate(async () => {
    const token = localStorage.getItem("jlptgo.session_token");
    const r = await fetch("/api/me", {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ current_level: "N2" }),
    });
    if (!r.ok) throw new Error(`level update failed: ${r.status}`);
    const user = await r.json();
    localStorage.setItem("jlptgo.auth.profile", JSON.stringify({ token, user }));
  });
  await page.reload();
}

export async function expectNoHorizontalOverflow(page: Page) {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(extra, `horizontal overflow at ${page.url()}`).toBeLessThanOrEqual(0);
}
