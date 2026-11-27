import { Fragment } from "react";

const MARK = /\{([^{}|]+)\|([^{}|]+)\}/g;

/** Strip the markup, keeping the base text. */
export function plainText(text: string): string {
  return text.replace(MARK, "$1");
}

/** Render `{漢字|かんじ}` markup as <ruby>, or as plain text when hidden.
 * Everything is a React text node, so content can never inject markup. */
export function Furigana({ text, show }: { text: string; show: boolean }) {
  if (!show) return <>{plainText(text)}</>;
  // split with two capture groups yields [plain, base, reading, plain, …]
  const parts = text.split(MARK);
  const out = [];
  for (let i = 0; i < parts.length; i += 3) {
    out.push(<Fragment key={i}>{parts[i]}</Fragment>);
    if (i + 2 < parts.length) {
      out.push(
        <ruby key={i + 1}>{parts[i + 1]}<rp>（</rp><rt>{parts[i + 2]}</rt><rp>）</rp></ruby>);
    }
  }
  return <>{out}</>;
}
