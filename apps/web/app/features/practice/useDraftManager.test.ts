import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SaveDraftInput } from "../../api/endpoints/sessions";
import type { DraftSaveResult } from "../../api/dto/practice";
import { ApiError } from "../../api/errors";
import { useDraftManager } from "./useDraftManager";
import { loadPendingRetries } from "./pendingRetries";

/** Leaving the page inside the autosave debounce must not drop the choice. */
function fakeSave() {
  const calls: { sessionId: string; input: SaveDraftInput }[] = [];
  const acks: (() => Promise<void>)[] = [];
  const save = (sessionId: string, input: SaveDraftInput) => {
    calls.push({ sessionId, input });
    return new Promise<DraftSaveResult>((resolve) => {
      acks.push(async () => {
        resolve({ session_unit_id: input.session_unit_id,
          question_id: input.question_id,
          chosen_option_id: input.chosen_option_id,
          row_version: input.expected_row_version + 1 });
        await Promise.resolve();
      });
    });
  };
  return { calls, save, ack: (i: number) => act(() => acks[i]!()) };
}

function setup(opts: { persist?: boolean } = {}) {
  const server = fakeSave();
  const hook = renderHook(
    ({ unit }) => useDraftManager("s-1", unit, { save: server.save, ...opts }),
    { initialProps: { unit: "su-1" } });
  act(() => hook.result.current.registerQuestions(["q1", "q2"]));
  return { ...server, hook };
}

beforeEach(() => { vi.useFakeTimers(); window.localStorage.clear(); });
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("useDraftManager leaving the page", () => {
  it("sends the unsaved choice at once on unmount, exactly once", async () => {
    const { calls, hook, ack } = setup();
    act(() => hook.result.current.select("q1", "a"));
    expect(calls).toHaveLength(0);
    hook.unmount();
    expect(calls.map((c) => c.input)).toEqual([{ session_unit_id: "su-1",
      question_id: "q1", chosen_option_id: "a", expected_row_version: 0 }]);
    await ack(0);
    act(() => { vi.advanceTimersByTime(5000); });
    expect(calls).toHaveLength(1);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("sends on pagehide and keeps a retry record until the server acks", async () => {
    const { calls, hook, ack } = setup();
    act(() => hook.result.current.select("q1", "a"));
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    expect(calls).toHaveLength(1);
    expect(loadPendingRetries("s-1")).toMatchObject(
      [{ questionId: "q1", optionId: "a", knownVersion: 0 }]);
    await ack(0);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("sends when the tab is hidden, without a duplicate from the debounce", () => {
    const { calls, hook } = setup();
    act(() => hook.result.current.select("q1", "a"));
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    act(() => { document.dispatchEvent(new Event("visibilitychange")); });
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    act(() => { vi.advanceTimersByTime(5000); });
    expect(calls).toHaveLength(1);
  });

  it("follows an in-flight save with the newer choice after unmount", async () => {
    const { calls, hook, ack } = setup();
    act(() => hook.result.current.select("q1", "a"));
    act(() => { vi.advanceTimersByTime(800); });
    act(() => hook.result.current.select("q1", "b"));
    hook.unmount();
    expect(calls).toHaveLength(1);
    // a real reload never sees the ack: the intent waits for the new page
    expect(loadPendingRetries("s-1")).toMatchObject(
      [{ questionId: "q1", optionId: "b", knownVersion: 1 }]);
    await ack(0);
    expect(calls[1]!.input).toMatchObject(
      { chosen_option_id: "b", expected_row_version: 1 });
    await ack(1);
    act(() => { vi.advanceTimersByTime(5000); });
    expect(calls).toHaveLength(2);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("saves under the unit the choice was made in, even after switching unit", () => {
    const { calls, hook } = setup();
    act(() => hook.result.current.select("q1", "a"));
    hook.rerender({ unit: "su-2" });
    hook.unmount();
    expect(calls[0]!.input.session_unit_id).toBe("su-1");
  });

  it("sends nothing for submitted questions", () => {
    const { calls, hook } = setup();
    act(() => hook.result.current.select("q1", "a"));
    act(() => hook.result.current.markSubmitted(["q1"]));
    hook.unmount();
    act(() => { vi.advanceTimersByTime(5000); });
    expect(calls).toHaveLength(0);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("keeps Quick Practice selections local", () => {
    const { calls, hook } = setup({ persist: false });
    act(() => hook.result.current.select("q1", "a"));
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    hook.unmount();
    expect(calls).toHaveLength(0);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });
});

const conflict = (version: number) => new ApiError(409, "draft_version_conflict",
  "stale", { current_row_version: version });

describe("useDraftManager version conflicts resolve without asking", () => {
  function rejecting(errors: ApiError[]) {
    const calls: SaveDraftInput[] = [];
    const save = (_: string, input: SaveDraftInput) => {
      calls.push(input);
      const error = errors.shift();
      return error ? Promise.reject(error) : Promise.resolve({
        session_unit_id: input.session_unit_id, question_id: input.question_id,
        chosen_option_id: input.chosen_option_id,
        row_version: input.expected_row_version + 1 });
    };
    const onRejected = vi.fn();
    const hook = renderHook(() => useDraftManager("s-1", "su-1", { save, onRejected }));
    act(() => hook.result.current.registerQuestions(["q1"]));
    return { calls, hook, onRejected };
  }
  // one act per step: React must re-render between timers, as in a browser
  const wait = async () => {
    for (let i = 0; i < 10; i++) await act(() => vi.advanceTimersByTimeAsync(800));
  };

  it("resends the current choice on top of the server's version", async () => {
    const { calls, hook } = rejecting([conflict(4)]);
    act(() => hook.result.current.select("q1", "a"));
    await wait();
    expect(calls.map((c) => [c.chosen_option_id, c.expected_row_version]))
      .toEqual([["a", 0], ["a", 4]]);
    expect(hook.result.current.state.questions.q1).toMatchObject(
      { status: "saved", optionId: "a", rowVersion: 5 });
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("gives up after repeated conflicts and reports a failed save", async () => {
    const { calls, hook } = rejecting([1, 2, 3, 4, 5, 6].map(conflict));
    act(() => hook.result.current.select("q1", "a"));
    await wait();
    expect(calls).toHaveLength(4);
    expect(hook.result.current.state.questions.q1!.status).toBe("save_error");
    expect(loadPendingRetries("s-1")).toMatchObject(
      [{ optionId: "a", knownVersion: 4 }]);
  });

  it("does not retry a locked or ended practice; the view re-reads it", async () => {
    const { calls, hook, onRejected } = rejecting(
      [new ApiError(409, "session_not_active", "ended")]);
    act(() => hook.result.current.select("q1", "a"));
    await wait();
    expect(calls).toHaveLength(1);
    expect(onRejected).toHaveBeenCalledTimes(1);
    expect(hook.result.current.displayValue("q1")).toBeNull();
    expect(loadPendingRetries("s-1")).toEqual([]);
  });

  it("still saves a choice that conflicts while the page is being left", async () => {
    const { calls, hook } = rejecting([conflict(2)]);
    act(() => hook.result.current.select("q1", "a"));
    hook.unmount();
    await wait();
    expect(calls.map((c) => c.expected_row_version)).toEqual([0, 2]);
    expect(loadPendingRetries("s-1")).toEqual([]);
  });
});
