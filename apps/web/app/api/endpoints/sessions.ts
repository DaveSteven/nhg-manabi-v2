import { apiFetch } from "../client";
import { parseDto } from "../dto/exam";
import {
  CreateSessionResponseSchema,
  DraftSaveResultSchema,
  DraftsListSchema,
  FeedbackPayloadSchema,
  FinishResponseSchema,
  PracticeSessionSchema,
  ResultsResponseSchema,
  SubmitResultSchema,
  type DraftSaveResult,
  type DraftsList,
  type FeedbackMode,
  type FeedbackPayload,
  type FinishResponse,
  type PracticeSession,
  type ResultsResponse,
  type SubmitResult,
  TranscriptPayloadSchema,
  type TranscriptPayload,
  PracticeStatusSchema,
  type PracticeStatus,
} from "../dto/practice";

/**
 * 404 with detail "no active practice" is the normal idle state — callers
 * translate it via ApiError (status 404) into "no active session", never
 * an error banner.
 */
/**
 * Quick Practice (quick-practice.md v2.0): one unit, fixed immediate
 * feedback, own `quick_practice` mode — never conflicts with an active
 * 专项练习 session. A stale quick session is silently replaced by the
 * server; a 409 here only means a concurrent double-click race.
 */
export function createQuickSession(
  input: { release_id: string; unit_id: string },
  signal?: AbortSignal,
): Promise<PracticeSession> {
  return apiFetch("/api/quick-practice/sessions",
    { method: "POST", body: input, signal })
    .then((p) => parseDto(CreateSessionResponseSchema,
                          "POST /api/quick-practice/sessions", p));
}

/**
 * 历年试卷「练习本大题」: one ordinary `practice` session over every Unit of
 * a 問題N layer, in paper order, fixed immediate feedback. Ordinary mode, so
 * it replaces the single resumable practice (ADR-0016), never the quick slot.
 */
export function createLayerSession(
  input: { units: { release_id: string; unit_id: string }[] },
  signal?: AbortSignal,
): Promise<PracticeSession> {
  return apiFetch("/api/practice/sessions",
    { method: "POST",
      body: { feedback_mode: "immediate", units: input.units }, signal })
    .then((p) => parseDto(CreateSessionResponseSchema,
                          "POST /api/practice/sessions", p));
}

export function getCurrentSession(signal?: AbortSignal): Promise<PracticeSession> {
  return apiFetch("/api/practice/sessions/current", { signal })
    .then((p) => parseDto(PracticeSessionSchema, "GET /api/practice/sessions/current", p));
}

export function getSession(sessionId: string,
                           signal?: AbortSignal): Promise<PracticeSession> {
  return apiFetch(`/api/practice/sessions/${encodeURIComponent(sessionId)}`, { signal })
    .then((p) => parseDto(PracticeSessionSchema, `GET session ${sessionId}`, p));
}

export interface SaveDraftInput {
  session_unit_id: string;
  question_id: string;
  chosen_option_id: string | null;
  expected_row_version: number; // 0 = no draft saved yet
}

export function saveDraft(sessionId: string, input: SaveDraftInput,
                          signal?: AbortSignal): Promise<DraftSaveResult> {
  return apiFetch(
    `/api/practice/sessions/${encodeURIComponent(sessionId)}/units/${encodeURIComponent(input.session_unit_id)}/drafts`,
    { method: "PUT", keepalive: true,
      body: { question_id: input.question_id,
              chosen_option_id: input.chosen_option_id,
              expected_row_version: input.expected_row_version },
      signal })
    .then((p) => parseDto(DraftSaveResultSchema, "PUT drafts", p));
}

export function getDrafts(sessionId: string,
                          signal?: AbortSignal): Promise<DraftsList> {
  return apiFetch(
    `/api/practice/sessions/${encodeURIComponent(sessionId)}/drafts`, { signal })
    .then((p) => parseDto(DraftsListSchema, "GET drafts", p));
}

export interface SubmitUnitInput {
  session_unit_id: string;
  /** Absent questions count as skip; null chosen_option_id = explicit skip. */
  answers: { question_id: string; chosen_option_id: string | null }[];
}

export function submitUnit(sessionId: string, input: SubmitUnitInput,
                           signal?: AbortSignal): Promise<SubmitResult> {
  return apiFetch(
    `/api/practice/sessions/${encodeURIComponent(sessionId)}/units/${encodeURIComponent(input.session_unit_id)}/submit`,
    { method: "POST", body: { answers: input.answers }, signal })
    .then((p) => parseDto(SubmitResultSchema, "POST submit", p));
}

export function getUnitFeedback(sessionId: string, sessionUnitId: string,
                                signal?: AbortSignal): Promise<FeedbackPayload> {
  return apiFetch(
    `/api/practice/sessions/${encodeURIComponent(sessionId)}/units/${encodeURIComponent(sessionUnitId)}/feedback`,
    { signal })
    .then((p) => parseDto(FeedbackPayloadSchema, "GET feedback", p));
}

/**
 * Listening transcript — backend reveals it under the same gate as
 * feedback (immediate: unit submitted; end: session formally ended).
 * Locked units answer 409; this endpoint is only called when the UI
 * already knows the gate is open, so a 409 surfaces as an error state.
 */
export function getUnitTranscript(sessionId: string, sessionUnitId: string,
                                  signal?: AbortSignal): Promise<TranscriptPayload> {
  return apiFetch(
    `/api/practice/sessions/${encodeURIComponent(sessionId)}/units/${encodeURIComponent(sessionUnitId)}/transcript`,
    { signal })
    .then((p) => parseDto(TranscriptPayloadSchema, "GET transcript", p));
}

export function finishSession(sessionId: string,
                              signal?: AbortSignal): Promise<FinishResponse> {
  return apiFetch(`/api/practice/sessions/${encodeURIComponent(sessionId)}/finish`,
    { method: "POST", signal })
    .then((p) => parseDto(FinishResponseSchema, "POST finish", p));
}

/**
 * 统一反馈: submit the WHOLE session once. The body is the authoritative
 * final answer set; the server judges every unit and writes results in one
 * transaction (idempotent: an already-completed session returns its stored
 * results). Unanswered questions are simply absent or null.
 */
export function submitSession(
  sessionId: string,
  answers: { session_unit_id: string; question_id: string;
             chosen_option_id: string | null }[],
  signal?: AbortSignal,
): Promise<FinishResponse> {
  return apiFetch(`/api/practice/sessions/${encodeURIComponent(sessionId)}/submit`,
    { method: "POST", body: { answers }, signal })
    .then((p) => parseDto(FinishResponseSchema, "POST session submit", p));
}

export function getSessionResults(sessionId: string,
                                  signal?: AbortSignal): Promise<ResultsResponse> {
  return apiFetch(`/api/practice/sessions/${encodeURIComponent(sessionId)}/results`,
    { signal })
    .then((p) => parseDto(ResultsResponseSchema, "GET results", p));
}

/** Caller's own per-unit submission history for one exam (unit rows). */
export function getExamPracticeStatus(examId: string,
                                      signal?: AbortSignal): Promise<PracticeStatus> {
  return apiFetch(`/api/exams/${encodeURIComponent(examId)}/practice-status`,
    { signal })
    .then((p) => parseDto(PracticeStatusSchema, "GET practice-status", p));
}
