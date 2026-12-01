import { useCallback, useEffect, useReducer, useRef } from "react";
import { ApiError } from "../../api/errors";
import { saveDraft as practiceSaveDraft, type SaveDraftInput } from "../../api/endpoints/sessions";
import type { DraftSaveResult } from "../../api/dto/practice";
import {
  collectAnswers,
  draftReducer,
  displayOptionId,
  initialQuestionState,
  type DraftMachineState,
} from "./draftMachine";
import { clearPendingRetry, recordPendingRetry } from "./pendingRetries";

const AUTOSAVE_DEBOUNCE_MS = 800;
/** Consecutive version conflicts before a save is reported as failed. */
const MAX_REBASES = 3;

/** The server's row version when `cause` is a stale-version 409. */
function conflictVersion(cause: unknown): number | null {
  if (!(cause instanceof ApiError) || cause.code !== "draft_version_conflict") return null;
  const v = cause.details.current_row_version;
  return typeof v === "number" ? v : null;
}

export interface DraftManagerApi {
  state: DraftMachineState;
  registerQuestions(questionIds: string[]): void;
  hydrate(drafts: { questionId: string; optionId: string | null;
                    rowVersion: number }[]): void;
  select(questionId: string, optionId: string): void;
  clear(questionId: string): void;
  markSubmitted(questionIds: string[]): void;
  answers(): { question_id: string; chosen_option_id: string | null }[];
  displayValue(questionId: string): string | null;
  /** Send every unsaved choice now (also runs on unmount / page hide). */
  flushPending(): void;
}

/**
 * Binds the draft state machine to the drafts API: debounced merged
 * autosave carrying expected_row_version. Conflicts never ask the user
 * (ADR-0037): on 409 draft_version_conflict the choice just made is sent
 * again with the server's version; other 409s (submitted / ended) drop it
 * and call `onRejected` so the view re-reads the server. "saved" is only
 * ever shown after a server ack.
 *
 * `persist: false` (Quick Practice) keeps selections in pure React state:
 * no PUT /drafts calls, no hydrate, no conflicts — unsubmitted choices
 * reset on refresh/leave by design (quick-practice.md v2.0 §2).
 */
export function useDraftManager(sessionId: string,
                                sessionUnitId: string,
                                opts?: {
                                  persist?: boolean;
                                  /** Which session unit owns a question — lets one
                                   * manager save drafts across ALL units (统一反馈
                                   * navigates questions of every unit). */
                                  unitOf?: (questionId: string) => string | undefined;
                                  /** Draft endpoint (default: practice session drafts;
                                   * strict mock passes its own). */
                                  save?: (sessionId: string, input: SaveDraftInput)
                                    => Promise<DraftSaveResult>;
                                  /** The server refused a draft because the
                                   * unit or session is closed: reload it. */
                                  onRejected?: () => void;
                                }): DraftManagerApi {
  const persist = opts?.persist ?? true;
  const unitOfRef = useRef(opts?.unitOf);
  unitOfRef.current = opts?.unitOf;
  const saveRef = useRef(opts?.save ?? practiceSaveDraft);
  saveRef.current = opts?.save ?? practiceSaveDraft;
  const onRejectedRef = useRef(opts?.onRejected);
  onRejectedRef.current = opts?.onRejected;
  const rebases = useRef<Record<string, number>>({});
  const [state, dispatch] = useReducer(draftReducer, { questions: {} });
  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const stateRef = useRef(state);
  stateRef.current = state;
  // One PUT per question at a time: a debounce timer firing while a slower
  // save is still in flight would send a stale expected_row_version (409).
  // The value is the choice being sent.
  const inflight = useRef<Map<string, string | null>>(new Map());
  // Where a choice was made: it must be saved there even if the view has
  // moved on to another unit by the time it is sent.
  const owners = useRef<Record<string, { sessionId: string; sessionUnitId: string }>>({});
  // Newer choice waiting behind an in-flight save when the view went away.
  const queued = useRef<Map<string, string | null>>(new Map());
  const locked = useRef<Set<string>>(new Set()); // submitted: never save again
  const disposed = useRef(false);

  const flushQuestion = useCallback((questionId: string) => {
    const q = stateRef.current.questions[questionId];
    if (!q || q.status !== "dirty" || inflight.current.has(questionId)
        || locked.current.has(questionId)) return;
    const owner = owners.current[questionId] ?? {
      sessionId,
      sessionUnitId: unitOfRef.current?.(questionId) ?? sessionUnitId,
    };
    const send = (optionId: string | null, version: number) =>
      saveRef.current(owner.sessionId, {
        session_unit_id: owner.sessionUnitId,
        question_id: questionId,
        chosen_option_id: optionId,
        expected_row_version: version,
      });
    inflight.current.set(questionId, q.pendingOptionId);
    dispatch({ type: "saveStarted", questionId });
    send(q.pendingOptionId, q.rowVersion).then((result) => {
      inflight.current.delete(questionId);
      delete rebases.current[questionId];
      clearPendingRetry(owner.sessionId, questionId);
      const next = queued.current.get(questionId);
      queued.current.delete(questionId);
      if (!disposed.current) {
        dispatch({ type: "saveSucceeded", questionId,
                   optionId: result.chosen_option_id, rowVersion: result.row_version });
        // A newer edit made during the flight is flushed (with the fresh version).
        timers.current[questionId] = setTimeout(
          () => flushQuestion(questionId), AUTOSAVE_DEBOUNCE_MS);
        return;
      }
      // The view is gone, so its state no longer updates: send directly.
      if (next === undefined || next === result.chosen_option_id) return;
      send(next, result.row_version)
        .then(() => clearPendingRetry(owner.sessionId, questionId))
        .catch(() => recordPendingRetry({
          sessionId: owner.sessionId, questionId, optionId: next,
          knownVersion: result.row_version, time: new Date().toISOString(),
        }));
    }).catch((cause: unknown) => {
      inflight.current.delete(questionId);
      const latest = queued.current.get(questionId);
      queued.current.delete(questionId);
      const intent = latest !== undefined ? latest : q.pendingOptionId;
      const serverVersion = conflictVersion(cause);
      const record = (knownVersion: number) => recordPendingRetry({
        sessionId: owner.sessionId, questionId, optionId: intent,
        knownVersion, time: new Date().toISOString(),
      });
      if (cause instanceof ApiError && cause.status === 409 && serverVersion === null) {
        clearPendingRetry(owner.sessionId, questionId);
        dispatch({ type: "rejected", questionId });
        if (!disposed.current) onRejectedRef.current?.();
        return;
      }
      if (serverVersion !== null && disposed.current) {
        // Leaving the page: one direct resend on the current version.
        send(intent, serverVersion)
          .then(() => clearPendingRetry(owner.sessionId, questionId))
          .catch(() => record(serverVersion));
        return;
      }
      if (serverVersion !== null) {
        const n = (rebases.current[questionId] ?? 0) + 1;
        if (n <= MAX_REBASES) {
          rebases.current[questionId] = n;
          dispatch({ type: "rebase", questionId, rowVersion: serverVersion });
          clearTimeout(timers.current[questionId]);
          timers.current[questionId] = setTimeout(
            () => flushQuestion(questionId), AUTOSAVE_DEBOUNCE_MS);
          return;
        }
        delete rebases.current[questionId];
        dispatch({ type: "rebase", questionId, rowVersion: serverVersion });
      }
      dispatch({ type: "saveFailed", questionId,
                 message: cause instanceof Error ? cause.message : "保存失败" });
      record(serverVersion ?? q.rowVersion);
    });
  }, [sessionId, sessionUnitId]);

  const schedule = useCallback((questionId: string) => {
    if (!persist) return; // Quick Practice: local-only selections
    clearTimeout(timers.current[questionId]);
    timers.current[questionId] = setTimeout(
      () => flushQuestion(questionId), AUTOSAVE_DEBOUNCE_MS);
  }, [flushQuestion, persist]);

  const remember = useCallback((questionId: string) => {
    owners.current[questionId] = {
      sessionId,
      sessionUnitId: unitOfRef.current?.(questionId) ?? sessionUnitId,
    };
  }, [sessionId, sessionUnitId]);

  const select = useCallback((questionId: string, optionId: string) => {
    remember(questionId);
    dispatch({ type: "select", questionId, optionId });
    schedule(questionId);
  }, [remember, schedule]);

  const clear = useCallback((questionId: string) => {
    remember(questionId);
    dispatch({ type: "clear", questionId });
    schedule(questionId);
  }, [remember, schedule]);

  const markSubmitted = useCallback((questionIds: string[]) => {
    for (const id of questionIds) {
      locked.current.add(id);
      clearTimeout(timers.current[id]);
      queued.current.delete(id);
    }
    dispatch({ type: "submitted", questionIds });
  }, []);

  const flushPending = useCallback(() => {
    if (!persist) return;
    for (const [questionId, q] of Object.entries(stateRef.current.questions)) {
      if (q.status !== "dirty" && q.status !== "saving") continue;
      if (locked.current.has(questionId)) continue;
      const waiting = inflight.current.has(questionId)
        && inflight.current.get(questionId) !== q.pendingOptionId;
      // The page may not live to see an ack: leave a record that the next
      // visit replays if the server never got this choice. Behind an
      // in-flight save, that save will have moved the version by one.
      recordPendingRetry({
        sessionId: owners.current[questionId]?.sessionId ?? sessionId,
        questionId, optionId: q.pendingOptionId,
        knownVersion: waiting ? q.rowVersion + 1 : q.rowVersion,
        time: new Date().toISOString(),
      });
      if (waiting) queued.current.set(questionId, q.pendingOptionId);
      clearTimeout(timers.current[questionId]);
      flushQuestion(questionId);
    }
  }, [flushQuestion, persist, sessionId]);

  // Leaving inside the debounce window (route change, reload, closed or
  // backgrounded tab) sends the choice immediately instead of dropping it.
  const flushRef = useRef(flushPending);
  flushRef.current = flushPending;
  useEffect(() => {
    disposed.current = false;
    const pending = timers.current;
    const onPageHide = () => flushRef.current();
    const onVisibility = () => {
      if (document.visibilityState === "hidden") flushRef.current();
    };
    window.addEventListener("pagehide", onPageHide);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("pagehide", onPageHide);
      document.removeEventListener("visibilitychange", onVisibility);
      flushRef.current();
      disposed.current = true;
      Object.values(pending).forEach(clearTimeout);
    };
  }, []);

  return {
    state,
    registerQuestions: useCallback((questionIds: string[]) => {
      for (const id of questionIds) dispatch({ type: "registered", questionId: id });
    }, []),
    hydrate: useCallback((drafts) => dispatch({ type: "hydrated", drafts }), []),
    select,
    clear,
    markSubmitted,
    answers: useCallback(() => collectAnswers(stateRef.current.questions), []),
    displayValue: useCallback((questionId: string) => {
      const q = stateRef.current.questions[questionId];
      return q ? displayOptionId(q) : null;
    }, []),
    flushPending,
  };
}

export { initialQuestionState };
