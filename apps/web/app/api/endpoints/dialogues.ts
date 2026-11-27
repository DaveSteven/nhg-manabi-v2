import { apiFetch } from "../client";
import { parseDto } from "../dto/exam";
import { DialogueListSchema, DialogueSchema, type Dialogue,
         type DialogueSummary } from "../dto/dialogue";

export function getDialogues(signal?: AbortSignal): Promise<DialogueSummary[]> {
  return apiFetch("/api/dialogues", { signal })
    .then((p) => parseDto(DialogueListSchema, "GET dialogues", p).dialogues);
}

export function getDialogue(id: string, signal?: AbortSignal): Promise<Dialogue> {
  return apiFetch(`/api/dialogues/${encodeURIComponent(id)}`, { signal })
    .then((p) => parseDto(DialogueSchema, "GET dialogues/{id}", p));
}
