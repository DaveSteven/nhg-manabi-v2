/**
 * Pre-submit confirmation, ONLY for unanswered questions (quick-practice
 * spec §4.2/§8): fully-answered groups submit directly with no dialog.
 * Skip ≠ wrong is preserved downstream.
 */

import { Button, ButtonLink } from "../../components/Button";
export function UnansweredConfirmDialog({ count, submitting, onConfirm, onCancel,
                                         scope = "本组" }: {
  count: number;
  /** 本组 (per-unit submit) | 本次练习 (统一反馈 final submit). */
  scope?: string;
  submitting: boolean;
  onConfirm(): void;
  onCancel(): void;
}) {
  return (
    <div role="dialog" aria-modal="true" aria-label="还有题目未作答"
         className="dialog card">
      <h2>还有题目未作答</h2>
      <p>
        {scope}还有 <strong>{count}</strong> 题未作答。提交后将无法修改，确定继续吗？
      </p>
      <div className="dialog-actions">
        <Button variant="secondary" onClick={onCancel}>继续答题</Button>
        <Button variant="primary" loading={submitting}
                onClick={onConfirm}>
          {submitting ? "提交中…" : "确认提交"}
        </Button>
      </div>
    </div>
  );
}
