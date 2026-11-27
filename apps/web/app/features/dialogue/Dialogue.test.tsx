import { afterAll, afterEach, beforeAll, describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../../test/mocks/server";
import { renderRoutes, signInForTest } from "../../test/render";
import { authStore } from "../auth/authStore";
import StudyLayout from "../../routes/study";
import { DialogueListView } from "./DialogueList";
import { DialogueDetailView } from "./DialogueDetail";
import { defaultFurigana } from "./useDisplayPrefs";

const summary = (id: string, category: string, title_zh: string) => ({
  id, category, level: "N2-N1", title_ja: "{朝会|あさかい}", title_zh,
  keywords: ["朝会", "進捗"], scene: { place: "办公室", topic: "进度确认" },
});
const DETAIL = {
  ...summary("w-01", "职场", "早会"),
  speakers: [{ key: "a", name: "{佐々木|ささき}", role: "负责人" }],
  sections: [{ title: "开始", turns: [
    { speaker: "a", ja: "{今日|きょう}も<b>よろしく</b>。", zh: "今天也请多关照。" }] }],
  vocabulary: [{ word: "今日", reading: "きょう", zh: "今天" }],
  grammar: [],
  qa: [],
  exercises: [{ zh: "请多关照。", answer: "よろしくお{願|ねが}いします。" }],
};

beforeAll(() => server.listen());
afterEach(() => { server.resetHandlers(); authStore.clear(); window.localStorage.clear(); });
afterAll(() => server.close());

function render(url: string) {
  signInForTest("N5");
  return renderRoutes([{ path: "study", Component: StudyLayout, children: [
    { path: "dialogue", Component: DialogueListView },
    { path: "dialogue/:dialogueId", Component: DialogueDetailView },
  ] }], url);
}

const serveDetail = (data: object = DETAIL) =>
  server.use(http.get("*/api/dialogues/w-01", () => HttpResponse.json(data)));

describe("会话 list", () => {
  it("groups by scene, ignores the user's level and highlights the nav item", async () => {
    server.use(http.get("*/api/dialogues", () => HttpResponse.json({ dialogues: [
      summary("s-01", "学校", "社团"), summary("w-01", "职场", "早会")] })));
    render("/study/dialogue");
    expect(await screen.findByRole("tab", { name: "学校" }))
      .toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("link", { name: /社团/ }))
      .toHaveAttribute("href", "/study/dialogue/s-01");
    expect(screen.queryByText("早会")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "职场" }));
    expect(screen.getByRole("link", { name: /早会/ })).toBeInTheDocument();
    const nav = within(screen.getByRole("navigation", { name: "主导航" }));
    expect(nav.getByRole("link", { name: "会话" })).toHaveClass("active");
  });

  it("says so when there is nothing yet", async () => {
    server.use(http.get("*/api/dialogues", () => HttpResponse.json({ dialogues: [] })));
    render("/study/dialogue");
    expect(await screen.findByText("暂时还没有会话。")).toBeInTheDocument();
  });
});

describe("会话 page", () => {
  it("toggles furigana and Chinese page-wide and remembers the choice", async () => {
    serveDetail();
    const view = render("/study/dialogue/w-01");
    const panel = await screen.findByRole("tabpanel", { name: "会话" });
    const furigana = screen.getByRole("switch", { name: "振り仮名" });
    const zh = screen.getByRole("switch", { name: "中文翻译" });
    expect(furigana).not.toBeChecked(); // N2-N1 default
    expect(zh).not.toBeChecked();
    expect(panel.querySelector("rt")).toBeNull();
    // section titles are source organisation only
    expect(within(panel).queryByText("开始")).not.toBeInTheDocument();
    expect(within(panel).queryByText("今天也请多关照。")).not.toBeInTheDocument();

    await userEvent.click(furigana);
    await userEvent.click(zh);
    expect(panel.querySelector("rt")).toHaveTextContent("ささき");
    expect(within(panel).getByText("今天也请多关照。")).toBeInTheDocument();
    // content is text, never markup
    expect(panel.querySelector("b")).toBeNull();
    expect(panel).toHaveTextContent("<b>よろしく</b>");

    view.unmount();
    serveDetail();
    render("/study/dialogue/w-01");
    expect(await screen.findByRole("switch", { name: "振り仮名" })).toBeChecked();
    expect(screen.getByRole("switch", { name: "中文翻译" })).toBeChecked();
  });

  it("hides empty tabs, keeps exercise prompts and collapses answers", async () => {
    serveDetail();
    render("/study/dialogue/w-01");
    await screen.findByRole("tab", { name: "中译日" });
    expect(screen.queryByRole("tab", { name: "句型" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "问答" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "中译日" }));
    expect(screen.getByText("1. 请多关照。")).toBeInTheDocument();
    const details = screen.getByText("日语答案").closest("details")!;
    expect(details).not.toHaveAttribute("open");
    await userEvent.click(screen.getByText("日语答案"));
    expect(details).toHaveAttribute("open");
  });

  it("reports an unknown dialogue", async () => {
    server.use(http.get("*/api/dialogues/w-01", () => HttpResponse.json(
      { detail: { code: "dialogue_not_found", message: "x" } }, { status: 404 })));
    render("/study/dialogue/w-01");
    expect(await screen.findByRole("alert")).toHaveTextContent("没有找到这篇会话");
  });

  it("shows furigana by default only for N5/N4 material", () => {
    expect(["N5", "N4-N3"].map(defaultFurigana)).toEqual([true, true]);
    expect(["N3", "N2-N1"].map(defaultFurigana)).toEqual([false, false]);
  });
});
