import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SaveDraftInput } from "../../api/endpoints/sessions";
import type { DraftSaveResult } from "../../api/dto/practice";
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
