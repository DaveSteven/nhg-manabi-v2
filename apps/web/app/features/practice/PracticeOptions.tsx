import type { FeedbackPayload } from "../../api/dto/practice";
import type { toViewModel } from "../content/toViewModel";
import { RichText } from "../content/richtext/RichText";

type ViewModel = ReturnType<typeof toViewModel>;

/**
 * Radio options of one practice question. `result` exists only once the
 * server has released feedback; then the submitted choice and the correct
 * option are marked in text (never by colour alone).
 */
export function PracticeOptions({ name, label, options, slotIds, selected, result, disabled, onSelect }: {
  name: string;
  label: string;
  options: ViewModel["questions"][number]["options"];
  slotIds: ViewModel["unit"]["slotIds"];
  selected: string | null;
  result: FeedbackPayload["questions"][number] | undefined;
  disabled: boolean;
  onSelect: (optionId: string) => void;
}) {
  const checked = result ? result.chosen_option_id : selected;
  return (
    <div role="radiogroup" aria-label={label}>
      {options.map((o) => {
        const chosen = result?.chosen_option_id === o.id;
        const correct = result?.correct_option_id === o.id;
        const cls = ["option-row",
          checked === o.id ? "option-selected" : "",
          correct ? "option-correct" : "",
          chosen && !correct ? "option-wrong" : ""].filter(Boolean).join(" ");
        return (
          <label key={o.id} lang="ja" className={cls}>
            <input type="radio" name={name} value={o.id}
                   checked={checked === o.id} disabled={disabled}
                   onChange={() => onSelect(o.id)} />
            <RichText value={o.content} slotIds={slotIds} />
            {chosen || correct ? (
              <span className="review-tags" lang="zh-CN">
                {chosen ? (
                  <span className={`review-tag ${correct ? "is-ok" : "is-bad"}`}>
                    {correct ? null : <span aria-hidden="true">× </span>}你的答案
                  </span>
                ) : null}
                {correct ? (
                  <span className="review-tag is-ok">
                    <span aria-hidden="true">✓ </span>正确答案
                  </span>
                ) : null}
              </span>
            ) : null}
          </label>
        );
      })}
    </div>
  );
}
