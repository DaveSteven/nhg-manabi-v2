import { useQuery } from "@tanstack/react-query";
import type { Dialogue, DialogueSummary } from "../../api/dto/dialogue";
import { getDialogue, getDialogues } from "../../api/endpoints/dialogues";
import { ApiError } from "../../api/errors";

export function useDialogueList() {
  return useQuery<DialogueSummary[], ApiError>({
    queryKey: ["dialogues"],
    queryFn: ({ signal }) => getDialogues(signal),
    retry: false,
  });
}

export function useDialogue(id: string) {
  return useQuery<Dialogue, ApiError>({
    queryKey: ["dialogues", id],
    queryFn: ({ signal }) => getDialogue(id, signal),
    retry: false,
  });
}
