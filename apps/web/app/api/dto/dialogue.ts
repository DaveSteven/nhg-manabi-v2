import { z } from "zod";

/** 情景会话 (ADR-0033). Japanese strings carry furigana markup
 * `{漢字|かんじ}`; one stored copy, the client decides whether to show it. */
const SummaryShape = {
  id: z.string(),
  category: z.string(),
  level: z.string(),
  title_ja: z.string(),
  title_zh: z.string(),
  keywords: z.array(z.string()),
  scene: z.strictObject({ place: z.string(), topic: z.string() }),
};
export const DialogueSummarySchema = z.strictObject(SummaryShape);
export type DialogueSummary = z.infer<typeof DialogueSummarySchema>;

export const DialogueListSchema = z.strictObject({
  dialogues: z.array(DialogueSummarySchema),
});

export const DialogueSchema = z.strictObject({
  ...SummaryShape,
  speakers: z.array(z.strictObject({
    key: z.string(), name: z.string(), role: z.string() })),
  sections: z.array(z.strictObject({
    title: z.string(),
    turns: z.array(z.strictObject({
      speaker: z.string(), ja: z.string(), zh: z.string() })),
  })),
  vocabulary: z.array(z.strictObject({
    word: z.string(), reading: z.string(), zh: z.string() })),
  grammar: z.array(z.strictObject({
    pattern: z.string(), meaning: z.string(),
    examples: z.array(z.strictObject({ ja: z.string(), zh: z.string() })),
  })),
  qa: z.array(z.strictObject({
    label: z.string(), question: z.string(), answer: z.string() })),
  exercises: z.array(z.strictObject({ zh: z.string(), answer: z.string() })),
});
export type Dialogue = z.infer<typeof DialogueSchema>;
