import { Link, useSearchParams } from "react-router";
import { describeLoadError } from "../../api/errors";
import { useNavSection } from "../../components/TopNav";
import { plainText } from "./Furigana";
import { useDialogueList } from "./useDialogues";

/**
 * 会话 `/study/dialogue` (ADR-0033): scene category tabs → one card per
 * dialogue. Not a course: no lesson numbers, progress or level filtering.
 */
export function DialogueListView() {
  useNavSection("dialogue");
  const [params, setParams] = useSearchParams();
  const query = useDialogueList();
  const all = query.data ?? [];
  const categories = [...new Set(all.map((d) => d.category))];
  const requested = params.get("category");
  const category = requested && categories.includes(requested)
    ? requested : (categories[0] ?? null);

  return (
    <section aria-label="会话" className="dialogue-page">
      <h1>会话</h1>
      <p className="text-aux">按场景阅读日语会话，自己朗读练习。AI 生成内容，可能有误。</p>
      {query.isPending ? (
        <p role="status">会话加载中…</p>
      ) : query.error ? (
        <p role="alert">{describeLoadError(query.error, "会话")}</p>
      ) : category === null ? (
        <p>暂时还没有会话。</p>
      ) : (
        <>
          <div className="tabs" role="tablist" aria-label="场景">
            {categories.map((c) => (
              <button key={c} type="button" role="tab" aria-selected={c === category}
                      onClick={() => setParams({ category: c }, { replace: true })}>
                {c}
              </button>
            ))}
          </div>
          <ul className="dialogue-grid" aria-label="会话列表">
            {all.filter((d) => d.category === category).map((d) => (
              <li key={d.id}>
                <Link className="card dialogue-card"
                      to={`/study/dialogue/${encodeURIComponent(d.id)}`}>
                  <span className="dialogue-card-head">
                    <span className="dialogue-card-title" lang="ja">{plainText(d.title_ja)}</span>
                    <span className="dialogue-level">{d.level}</span>
                  </span>
                  <span>{d.title_zh}</span>
                  <span className="dialogue-meta">{d.scene.place}</span>
                  <span className="dialogue-meta">{d.keywords.join(" · ")}</span>
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
