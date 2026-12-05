import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type { VmContentUnit } from "./viewModel";

/**
 * Shared-material layout (ADR-0018, ADR-0040): the one reading layout of
 * topic practice, paper practice, the mock exam and both reviews. Desktop is
 * two columns — the material scrolls with the page on the left, the question
 * panel stays `position: sticky` on the right (confined to this unit's
 * wrapper, so it never reaches the next article). The panel shows one question
 * at a time, switched by the number chips. Narrow screens stack.
 *
 * Linking is display-only DOM wiring: clicking a slot in the article
 * activates its question in the panel; the panel's number chips scroll the
 * article to the slot. Nothing here touches drafts or submission, and the
 * article is never re-rendered by activation.
 */
export type LayoutMode = "standalone" | "shared-material" | "cloze";

/**
 * ADR-0021: the layout follows the material structure, never the question
 * type name. A slot mapping makes it a cloze; any readable shared material
 * (text or image) makes it shared-material; audio units (listening) and units
 * without material stay standalone.
 */
export function layoutModeOf(c: VmContentUnit): LayoutMode {
  const hasText = c.materials.some((m) => m.kind === "passage" && m.content);
  const hasImage = c.materials.some((m) => m.kind === "image");
  const hasAudio = c.materials.some((m) => m.kind === "audio");
  if (hasAudio) return "standalone";
  if (hasText && c.unit.slotIds.length > 0) return "cloze";
  if (hasText || hasImage) return "shared-material";
  return "standalone";
}

/** Number chips with prev/next: how one question is picked within a unit. */
export function QuestionChips({ questions, active, numberOf, onSelect }: {
  questions: VmContentUnit["questions"];
  active: string | null;
  /** Display number for a question chip (default: the paper's printed number). */
  numberOf?: (q: VmContentUnit["questions"][number]) => string | number;
  onSelect: (questionId: string) => void;
}) {
  const idx = questions.findIndex((q) => q.id === active);
  return (
    <nav aria-label="本篇题号" className="panel-question-nav">
      <button type="button" aria-label="上一小题" disabled={idx <= 0}
              onClick={() => onSelect(questions[idx - 1]!.id)}>
        ‹
      </button>
      {questions.map((q) => (
        <button key={q.id} type="button"
                aria-current={q.id === active ? "true" : undefined}
                onClick={() => onSelect(q.id)}>
          {numberOf ? numberOf(q) : (q.printedNumber ?? q.position)}
        </button>
      ))}
      <button type="button" aria-label="下一小题"
              disabled={idx >= questions.length - 1}
              onClick={() => onSelect(questions[idx + 1]!.id)}>
        ›
      </button>
    </nav>
  );
}

export function SharedMaterialLayout({ content, material, footer, children, numberOf,
  focusRequest, onActiveChange, initialActive, pageScroll = true }: {
  content: VmContentUnit;
  /** Display number for a question chip (default: the paper's printed number). */
  numberOf?: (q: VmContentUnit["questions"][number]) => string | number;
  /** Question to start on (restoring a material page the user left). */
  initialActive?: string | null;
  /** The panel's active question changed (chip, slot, jump). */
  onActiveChange?: (questionId: string) => void;
  /** Programmatic activation (exam answer sheet jump): a new `n` re-focuses
   * the question and scrolls its slot into view, like clicking the chip. */
  focusRequest?: { id: string; n: number } | null;
  /** false: switching question never moves the page (review pages). */
  pageScroll?: boolean;
  material: ReactNode;
  footer: ReactNode;
  children: ReactNode; // the question list (<li data-question-id>)
}) {
  const mode = layoutModeOf(content);
  const split = mode !== "standalone";
  const imageOnly = split && !content.materials.some((m) => m.kind === "passage" && m.content);
  const multi = content.questions.length > 1;
  const root = useRef<HTMLDivElement>(null);
  const firstId = content.questions[0]?.id ?? null;
  const startId = initialActive && content.questions.some((q) => q.id === initialActive)
    ? initialActive : firstId;
  const [active, setActive] = useState<string | null>(startId);
  // A new unit starts at its first question.
  useEffect(() => { setActive(startId); },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [content.unit.id, firstId]);

  // Highlight active question card + slot without re-rendering the article.
  useEffect(() => {
    const el = root.current;
    if (!el || !split) return;
    el.querySelectorAll(".is-active-question").forEach((n) => n.classList.remove("is-active-question"));
    el.querySelectorAll(".is-active-slot").forEach((n) => n.classList.remove("is-active-slot"));
    if (!active) return;
    el.querySelector(`[data-question-id="${CSS.escape(active)}"]`)?.classList.add("is-active-question");
    const q = content.questions.find((x) => x.id === active);
    if (q?.slotId) {
      el.querySelector(`[data-slot-id="${CSS.escape(q.slotId)}"]`)?.classList.add("is-active-slot");
    }
  }, [active, split, content.questions]);

  const onActiveRef = useRef(onActiveChange);
  onActiveRef.current = onActiveChange;
  // The panel shows ONE question at a time when switching (CSS hides the
  // others); every question stays mounted so drafts are never lost.
  const focusQuestion = useCallback((qid: string) => {
    setActive(qid);
    onActiveRef.current?.(qid);
    const sc = root.current?.querySelector(".panel-scroll");
    if (sc) sc.scrollTop = 0;
  }, []);

  const gotoQuestion = (qid: string) => {
    focusQuestion(qid);
    const q = content.questions.find((x) => x.id === qid);
    if (pageScroll && q?.slotId) {
      // only move the page when the slot is not already comfortably visible
      const slot = root.current?.querySelector<HTMLElement>(
        `[data-slot-id="${CSS.escape(q.slotId)}"]`);
      if (slot) {
        const r = slot.getBoundingClientRect();
        const top = parseFloat(getComputedStyle(slot).scrollMarginTop) || 0;
        if (r.top < top || r.bottom > window.innerHeight - 24) {
          slot.scrollIntoView?.({ block: "center", behavior: "smooth" });
        }
      }
    }
  };
  const gotoRef = useRef(gotoQuestion);
  gotoRef.current = gotoQuestion;
  useEffect(() => {
    if (focusRequest && content.questions.some((q) => q.id === focusRequest.id)) {
      gotoRef.current(focusRequest.id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusRequest?.n]);

  if (!split) {
    return <>{material}{children}{footer}</>;
  }

  const onArticleClick = (e: React.MouseEvent) => {
    const slot = (e.target as HTMLElement).closest?.("[data-slot-id]");
    const slotId = slot?.getAttribute("data-slot-id");
    const q = content.questions.find((x) => x.slotId === slotId);
    if (q) focusQuestion(q.id);
  };
  return (
    <div className={`shared-material-layout${imageOnly ? " is-image-material" : ""}`}
         ref={root} data-layout-mode={mode}>
      {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions */}
      <div className="shared-material-article" onClick={onArticleClick}>
        {material}
      </div>
      <aside className="reading-question-panel" aria-label="答题面板">
        {multi ? (
          <QuestionChips questions={content.questions} active={active}
                         numberOf={numberOf} onSelect={gotoQuestion} />
        ) : null}
        <div className="panel-scroll">{children}</div>
        <div className="panel-footer">{footer}</div>
      </aside>
    </div>
  );
}
