import { useParams, useSearchParams } from "react-router";
import type { Dialogue } from "../../api/dto/dialogue";
import { describeLoadError } from "../../api/errors";
import { Breadcrumb } from "../../components/Breadcrumb";
import { useNavSection } from "../../components/TopNav";
import { Furigana, plainText } from "./Furigana";
import { useDialogue } from "./useDialogues";
import { useDisplayPrefs } from "./useDisplayPrefs";

const TABS = [
  { key: "dialogue", label: "会话" },
  { key: "vocabulary", label: "词汇" },
  { key: "grammar", label: "句型" },
  { key: "qa", label: "问答" },
  { key: "exercises", label: "中译日" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

interface Show { furigana: boolean; zh: boolean }

function Ja({ text, show }: { text: string; show: Show }) {
  return <span lang="ja" className="dialogue-ja"><Furigana text={text} show={show.furigana} /></span>;
}

/** Collapsed until asked for, so the learner can try saying it first. */
function Answer({ text, show }: { text: string; show: Show }) {
  return (
    <details className="dialogue-answer">
      <summary>日语答案</summary>
      <p><Ja text={text} show={show} /></p>
    </details>
  );
}

function Conversation({ data, show }: { data: Dialogue; show: Show }) {
  const speakers = new Map(data.speakers.map((s, i) => [s.key, { ...s, tone: i % 4 }]));
  return (
    <>
      {data.sections.map((section, i) => (
        <section key={i} className="dialogue-section">
          <h2>{section.title}</h2>
          <ol className="dialogue-turns">
            {section.turns.map((t, j) => {
              const s = speakers.get(t.speaker);
              return (
                <li key={j} className={`card dialogue-turn tone-${s?.tone ?? 0}`}>
                  <span className="dialogue-speaker" lang="ja">
                    {s ? <Furigana text={s.name} show={show.furigana} /> : t.speaker}
                  </span>
                  <p><Ja text={t.ja} show={show} /></p>
                  {show.zh ? <p className="dialogue-zh">{t.zh}</p> : null}
                </li>
              );
            })}
          </ol>
        </section>
      ))}
    </>
  );
}

function TabBody({ tab, data, show }: { tab: TabKey; data: Dialogue; show: Show }) {
  switch (tab) {
    case "dialogue":
      return <Conversation data={data} show={show} />;
    case "vocabulary":
      return (
        <ul className="dialogue-list">
          {data.vocabulary.map((w, i) => (
            <li key={i} className="card dialogue-word">
              <strong lang="ja">{w.word}</strong>
              <span lang="ja" className="dialogue-meta">{w.reading}</span>
              {show.zh ? <span className="dialogue-zh">{w.zh}</span> : null}
            </li>
          ))}
        </ul>
      );
    case "grammar":
      return (
        <ul className="dialogue-list">
          {data.grammar.map((g, i) => (
            <li key={i} className="card dialogue-block">
              <h2 lang="ja">{g.pattern}</h2>
              <p>{g.meaning}</p>
              <ul>
                {g.examples.map((x, j) => (
                  <li key={j}>
                    <p><Ja text={x.ja} show={show} /></p>
                    {show.zh ? <p className="dialogue-zh">{x.zh}</p> : null}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      );
    case "qa":
      return (
        <ol className="dialogue-list">
          {data.qa.map((q, i) => (
            <li key={i} className="card dialogue-block">
              <span className="dialogue-meta">{q.label}</span>
              <p><Ja text={q.question} show={show} /></p>
              <Answer text={q.answer} show={show} />
            </li>
          ))}
        </ol>
      );
    case "exercises":
      return (
        <ol className="dialogue-list">
          {data.exercises.map((e, i) => (
            <li key={i} className="card dialogue-block">
              {/* the Chinese here is the question itself: never hidden */}
              <p>{i + 1}. {e.zh}</p>
              <Answer text={e.answer} show={show} />
            </li>
          ))}
        </ol>
      );
  }
}

function DialogueContent({ data }: { data: Dialogue }) {
  const [params, setParams] = useSearchParams();
  const prefs = useDisplayPrefs(data.level);
  const tabs = TABS.filter((t) => t.key === "dialogue" || data[t.key].length > 0);
  const tab = tabs.find((t) => t.key === params.get("tab"))?.key ?? "dialogue";

  return (
    <>
      <h1 lang="ja"><Furigana text={data.title_ja} show={prefs.furigana} /></h1>
      <p>{data.title_zh} <span className="dialogue-level">{data.level}</span></p>
      <p className="dialogue-meta">场景：{data.scene.place} · {data.scene.topic}</p>
      <ul className="dialogue-cast" aria-label="角色">
        {data.speakers.map((s) => (
          <li key={s.key}><span lang="ja">{plainText(s.name)}</span>：{s.role}</li>
        ))}
      </ul>
      <div className="dialogue-switches" role="group" aria-label="显示设置">
        <label>
          <input type="checkbox" role="switch" checked={prefs.furigana}
                 onChange={(e) => prefs.setFurigana(e.target.checked)} />
          振り仮名
        </label>
        <label>
          <input type="checkbox" role="switch" checked={prefs.zh}
                 onChange={(e) => prefs.setZh(e.target.checked)} />
          中文翻译
        </label>
      </div>
      <div className="tabs" role="tablist" aria-label="学习内容">
        {tabs.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={t.key === tab}
                  onClick={() => setParams({ tab: t.key }, { replace: true })}>
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-label={tabs.find((t) => t.key === tab)!.label}>
        <TabBody key={tab} tab={tab} data={data} show={prefs} />
      </div>
      <p className="text-aux">AI 生成内容，可能有误。</p>
    </>
  );
}

/** 会话页 `/study/dialogue/:dialogueId` (ADR-0033): read and say it yourself;
 * no audio, recording or scoring in this version. */
export function DialogueDetailView() {
  useNavSection("dialogue");
  const { dialogueId = "" } = useParams();
  const query = useDialogue(dialogueId);

  return (
    <section aria-label="会话内容" className="dialogue-page">
      <Breadcrumb items={[
        { label: "会话", to: query.data
          ? `/study/dialogue?category=${encodeURIComponent(query.data.category)}`
          : "/study/dialogue" },
        { label: query.data ? query.data.title_zh : "内容" },
      ]} />
      {query.isPending ? (
        <p role="status">会话加载中…</p>
      ) : query.error ? (
        <p role="alert">
          {query.error.status === 404
            ? "没有找到这篇会话。" : describeLoadError(query.error, "会话")}
        </p>
      ) : (
        <DialogueContent key={query.data.id} data={query.data} />
      )}
    </section>
  );
}
