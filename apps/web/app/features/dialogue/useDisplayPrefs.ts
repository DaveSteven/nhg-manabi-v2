import { useState } from "react";

const FURIGANA_KEY = "dialogue.furigana";
const ZH_KEY = "dialogue.zh";

function read(key: string): boolean | null {
  try {
    const v = window.localStorage.getItem(key);
    return v === "1" ? true : v === "0" ? false : null;
  } catch {
    return null;
  }
}

function write(key: string, on: boolean): void {
  try {
    window.localStorage.setItem(key, on ? "1" : "0");
  } catch {
    /* private mode: the choice lasts for this page only */
  }
}

/** Easier material (a level starting at N5/N4) shows furigana by default. */
export function defaultFurigana(level: string): boolean {
  return /^N[45]/.test(level);
}

/** The two page-wide switches (ADR-0033). An explicit choice is remembered in
 * this browser and wins over the level default. */
export function useDisplayPrefs(level: string) {
  const [furigana, setFurigana] = useState(() => read(FURIGANA_KEY));
  const [zh, setZh] = useState(() => read(ZH_KEY));
  return {
    furigana: furigana ?? defaultFurigana(level),
    zh: zh ?? false,
    setFurigana: (on: boolean) => { write(FURIGANA_KEY, on); setFurigana(on); },
    setZh: (on: boolean) => { write(ZH_KEY, on); setZh(on); },
  };
}
