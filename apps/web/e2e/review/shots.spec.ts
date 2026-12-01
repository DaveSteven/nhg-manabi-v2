import { mkdirSync } from "node:fs";
import { webkit, type Browser, type Page } from "@playwright/test";
import { expect, login, test } from "../helpers";

const OUT = "e2e/.artifacts/shots";
/** A real N2 paper that has every layout, including a multi-slot cloze. */
const REVIEW_EXAM = "JLPTGO-N2-2010-12";
const VIEWPORTS = [
  { name: "375", width: 375, height: 740 },
  { name: "768", width: 768, height: 1000 },
  { name: "1440", width: 1440, height: 900 },
];

interface Outline {
  release_id: string;
  sections: { subject: string; layers: { units: { unit_id: string; kind: string; question_count: number }[] }[] }[];
}

/** Authenticated API call from inside the page. */
function api<T>(page: Page, path: string, body?: unknown): Promise<T> {
  return page.evaluate(async ([p, b]) => {
    const r = await fetch(p as string, {
      method: b ? "POST" : "GET",
      headers: {
        Authorization: `Bearer ${localStorage.getItem("jlptgo.session_token")}`,
        "Content-Type": "application/json",
      },
      body: b ? JSON.stringify(b) : undefined,
    });
    if (!r.ok) throw new Error(`${p}: ${r.status} ${await r.text()}`);
    return r.json();
  }, [path, body] as const) as Promise<T>;
}

async function walk(browser: Browser, baseURL: string, tag: string,
                    vp: (typeof VIEWPORTS)[number], notes: string[]) {
  const context = await browser.newContext({
    baseURL, locale: "zh-CN", timezoneId: "Asia/Tokyo",
    viewport: { width: vp.width, height: vp.height },
    hasTouch: vp.width < 768,
  });
  const page = await context.newPage();
  const dir = `${OUT}/${tag}-${vp.name}`;
  mkdirSync(dir, { recursive: true });
  page.on("pageerror", (e) => notes.push(`${tag}-${vp.name} pageerror ${e.message}`));

  const shot = async (name: string) => {
    await page.waitForLoadState("networkidle");
    await expect(page.getByText(/(加载|恢复).{0,6}中(…|\.\.\.)/)).toHaveCount(0);
    await page.evaluate(() => document.fonts.ready);
    const extra = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (extra > 0) notes.push(`${tag}-${vp.name} ${name}: horizontal overflow ${extra}px`);
    await page.screenshot({ path: `${dir}/${name}.png`, animations: "disabled" });
    await page.screenshot({ path: `${dir}/${name}.full.png`, fullPage: true, animations: "disabled" });
  };
  const visit = async (path: string, name: string) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
    await shot(name);
  };
  /** A failed step is recorded, not fatal: the other pages still get shots. */
  const step = async (name: string, run: () => Promise<void>) => {
    try { await run(); } catch (e) {
      notes.push(`${tag}-${vp.name} step ${name} failed: ${String(e).split("\n")[0]}`);
    }
  };

  await visit("/login", "login");
  await login(page);
  const exams = await api<{ exam_id: string; level: string }[] | { items: never }>(page, "/api/exams");
  const examId = (exams as { exam_id: string; level: string }[]).find((e) => e.exam_id === REVIEW_EXAM)!.exam_id;
  const outline = await api<Outline>(page, `/api/exams/${examId}`);
  const units = (subject: string) => outline.sections
    .filter((s) => s.subject === subject).flatMap((s) => s.layers.flatMap((l) => l.units));
  const answerFirst = async () => {
    await page.getByRole("radiogroup", { name: /题选项$/ }).filter({ visible: true })
      .first().locator("label").first().click();
  };
  const quick = async (unitId: string, name: string) => {
    const s = await api<{ id: string }>(page, "/api/quick-practice/sessions",
      { release_id: outline.release_id, unit_id: unitId });
    await visit(`/study/practice/${s.id}`, name);
    await answerFirst();
    await shot(`${name}-selected`);
    await page.getByRole("button", { name: /^提交/ }).click();
    const confirm = page.getByRole("dialog");
    if (await confirm.isVisible().catch(() => false)) {
      await shot(`${name}-confirm`);
      await confirm.getByRole("button", { name: /确认/ }).click();
    }
    await expect(page.locator(".feedback").filter({ visible: true }).first()).toBeVisible();
    await shot(`${name}-feedback`);
  };

  await step("home", () => visit("/study", "home"));
  await step("nav", async () => {
    const toggle = page.getByRole("button", { name: "展开菜单" });
    if (await toggle.isVisible()) { await toggle.click(); await shot("nav-open"); }
  });
  await step("scrolled", async () => {
    await page.goto("/study/exams");
    await page.waitForLoadState("networkidle");
    await shot("exams");
    await page.mouse.wheel(0, 700);
    await page.waitForTimeout(600);
    await page.screenshot({ path: `${dir}/exams-scrolled.png` });
  });
  await step("exam", () => visit(`/study/exams/${examId}`, "exam-detail"));
  await step("exam-expanded", async () => {
    await page.getByRole("tab", { name: /读解|読解/ }).click();
    await page.locator("button[aria-expanded].layer-toggle").first().click();
    await shot("exam-detail-reading");
  });
  await step("topic", async () => {
    await visit("/study/practice?subject=reading", "topic");
    await page.getByRole("radiogroup", { name: "题型" }).locator("label").first().click();
    await shot("topic-config");
  });
  await step("vocab", () => quick(units("vocabulary")[0]!.unit_id, "vocab"));
  await step("cloze", () => quick(units("grammar").find((u) => u.question_count >= 4)!.unit_id, "cloze"));
  await step("reading", () => quick(units("reading").filter((u) => u.question_count > 1).at(-1)!.unit_id, "reading"));
  await step("listening", async () => {
    await quick(units("listening")[0]!.unit_id, "listening");
    await page.getByRole("button", { name: /原文/ }).first().click();
    await page.waitForTimeout(500);
    await shot("listening-transcript");
  });
  await step("unified", async () => {
    await page.goto("/study/practice?subject=vocabulary");
    await page.getByRole("radiogroup", { name: "题型" }).locator("label").first().click();
    await page.getByRole("radiogroup", { name: "反馈方式" }).getByText(/统一反馈/).click();
    await page.getByRole("button", { name: "开始练习" }).click();
    await page.waitForURL(/\/study\/practice\/[^/?]+$/);
    await expect(page.getByRole("radiogroup", { name: /题选项$/ }).first()).toBeVisible();
    // Wait for the autosave before leaving (it is debounced by 800ms).
    const saved = page.waitForResponse((r) => r.url().endsWith("/drafts")
      && r.request().method() === "PUT" && r.ok());
    await answerFirst();
    await saved;
    await shot("unified");
    await visit("/study", "home-continue");
    await page.goBack();
    const strip = page.getByRole("navigation", { name: "题目导航" }).getByRole("button");
    await strip.last().click();
    await page.getByRole("button", { name: "完成并提交练习" }).click();
    await shot("unified-confirm");
    await page.getByRole("dialog").getByRole("button", { name: /确认/ }).click();
    await page.waitForURL(/\/results$/);
    await shot("results");
  });
  await step("learning", () => visit("/study/learning", "learning"));
  await step("history", () => visit("/study/learning?tab=history", "learning-history"));
  await step("records", () => visit("/study/learning?tab=records", "learning-records"));
  await step("supplementary", () => visit("/study/supplementary", "supplementary"));
  await step("distribution", () => visit("/study/answer-distribution", "distribution"));
  await step("dialogue", async () => {
    await visit("/study/dialogue", "dialogue");
    await page.getByRole("list", { name: "会话列表" }).getByRole("link").first().click();
    await expect(page.getByRole("tabpanel")).toBeVisible();
    await shot("dialogue-detail");
    await page.getByRole("switch", { name: /振り仮名/ }).check();
    await page.getByRole("switch", { name: /中文翻译/ }).check();
    await shot("dialogue-detail-ruby-zh");
  });
  await step("account", () => visit("/study/account", "account"));
  await step("mock", () => visit(`/study/exams/${examId}/mock`, "mock-intro"));
  await context.close();
}

test("capture review screenshots", async ({ browser, baseURL }) => {
  const notes: string[] = [];
  for (const vp of VIEWPORTS) await walk(browser, baseURL!, "chromium", vp, notes);
  const safari = await webkit.launch();
  await walk(safari, baseURL!, "webkit", VIEWPORTS[0]!, notes);
  await safari.close();
  console.log(notes.length ? notes.join("\n") : "no notes");
});
