import { describe, expect, it } from "vitest";
import {
  answersForUnit,
  collectAnswers,
  draftReducer,
  initialQuestionState,
  displayOptionId,
  type DraftMachineState,
} from "./draftMachine";

function state(): DraftMachineState {
  return { questions: {} };
}
function withQ(s = state(), id = "q1") {
  return draftReducer(s, { type: "registered", questionId: id });
}

function run(s: DraftMachineState, action: Parameters<typeof draftReducer>[1]) {
  return draftReducer(s, action);
}

describe("draftMachine transition matrix", () => {
  it("registers questions idempotently", () => {
    const s = withQ(state());
    const s2 = run(s, { type: "registered", questionId: "q1" });
    expect(s2.questions.q1).toEqual(initialQuestionState());
  });

  it("select transitions idle → dirty", () => {
    let s = withQ(state());
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    expect(s.questions.q1!.status).toBe("dirty");
    expect(s.questions.q1!.pendingOptionId).toBe("o1");
  });

  it("clear transitions to dirty with null pending", () => {
    let s = withQ(state());
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    s = run(s, { type: "clear", questionId: "q1" });
    expect(s.questions.q1!.pendingOptionId).toBeNull();
    expect(s.questions.q1!.status).toBe("dirty");
  });

  it("saveStarted requires dirty; saveSucceeded acks version", () => {
    let s = withQ(state());
    s = run(s, { type: "saveStarted", questionId: "q1" }); // no-op when idle
    expect(s.questions.q1!.status).toBe("idle");
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    s = run(s, { type: "saveStarted", questionId: "q1" });
    expect(s.questions.q1!.status).toBe("saving");
    s = run(s, { type: "saveSucceeded", questionId: "q1", optionId: "o1", rowVersion: 3 });
    expect(s.questions.q1!.status).toBe("saved");
    expect(s.questions.q1!.rowVersion).toBe(3);
    expect(s.questions.q1!.pendingOptionId).toBeNull();
  });

  it("edit during saving → new local edit keeps dirty after ack", () => {
    let s = withQ(state());
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    s = run(s, { type: "saveStarted", questionId: "q1" });
    // user changes mind mid-save
    s = run(s, { type: "select", questionId: "q1", optionId: "o2" });
    expect(s.questions.q1!.status).toBe("dirty");
    // old save acks o1 → still dirty because pending o2 differs
    s = run(s, { type: "saveSucceeded", questionId: "q1", optionId: "o1", rowVersion: 2 });
    expect(s.questions.q1!.status).toBe("dirty");
    expect(s.questions.q1!.optionId).toBe("o1");
    expect(s.questions.q1!.pendingOptionId).toBe("o2");
  });

  it("saveFailed keeps the local selection and message", () => {
    let s = withQ(state());
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    s = run(s, { type: "saveFailed", questionId: "q1", message: "网络错误" });
    expect(s.questions.q1!.status).toBe("save_error");
    expect(s.questions.q1!.pendingOptionId).toBe("o1");
    expect(s.questions.q1!.errorMessage).toBe("网络错误");
  });

  it("rebase keeps the user's choice and takes the server's row version", () => {
    let s = run(withQ(state()), { type: "select", questionId: "q1", optionId: "o2" });
    s = run(s, { type: "saveStarted", questionId: "q1" });
    s = run(s, { type: "rebase", questionId: "q1", rowVersion: 7 });
    expect(s.questions.q1).toMatchObject(
      { status: "dirty", pendingOptionId: "o2", rowVersion: 7 });
  });

  it("rejected drops the unsaved choice back to the server value", () => {
    let s = run(withQ(state()),
      { type: "hydrated", drafts: [{ questionId: "q1", optionId: "o1", rowVersion: 1 }] });
    s = run(s, { type: "select", questionId: "q1", optionId: "o2" });
    s = run(s, { type: "rejected", questionId: "q1" });
    expect(s.questions.q1).toMatchObject(
      { status: "saved", optionId: "o1", pendingOptionId: null });
  });

  it("hydrated marks server drafts as saved truth", () => {
    const s = run(state(), { type: "hydrated", drafts: [
      { questionId: "q1", optionId: "o1", rowVersion: 4 },
    ] });
    expect(s.questions.q1!.status).toBe("saved");
    expect(s.questions.q1!.rowVersion).toBe(4);
  });

  it("submitted locks pending edits but keeps last display value", () => {
    let s = withQ(state());
    s = run(s, { type: "select", questionId: "q1", optionId: "o1" });
    s = run(s, { type: "submitted", questionIds: ["q1"] });
    expect(s.questions.q1!.pendingOptionId).toBeNull();
    expect(displayOptionId(s.questions.q1!)).toBe("o1");
  });

  it("collectAnswers uses display values; null = explicit skip", () => {
    let s = state();
    for (const id of ["qa", "qb"]) s = run(s, { type: "registered", questionId: id });
    s = run(s, { type: "select", questionId: "qa", optionId: "oa" });
    const answers = collectAnswers(s.questions);
    expect(answers).toContainEqual({ question_id: "qa", chosen_option_id: "oa" });
    expect(answers).toContainEqual({ question_id: "qb", chosen_option_id: null });
  });
});

describe("answersForUnit", () => {
  it("drops answers of questions from a previously practiced unit", () => {
    const all = [
      { question_id: "u04-q01", chosen_option_id: "u04-q01-o3" },
      { question_id: "u05-q01", chosen_option_id: "u05-q01-o3" },
    ];
    expect(answersForUnit(all, ["u05-q01"])).toEqual([
      { question_id: "u05-q01", chosen_option_id: "u05-q01-o3" },
    ]);
  });
});

describe("R2 · reselect races while a save is in flight", () => {
  const hydratedA = () => run(withQ(), { type: "hydrated", drafts: [
    { questionId: "q1", optionId: "A", rowVersion: 1 }] });

  it("A→B→A during saving ends on A (not B)", () => {
    let s = hydratedA();
    s = run(s, { type: "select", questionId: "q1", optionId: "B" });
    s = run(s, { type: "saveStarted", questionId: "q1" });
    s = run(s, { type: "select", questionId: "q1", optionId: "A" });
    expect(displayOptionId(s.questions.q1!)).toBe("A");
    s = run(s, { type: "saveSucceeded", questionId: "q1", optionId: "B", rowVersion: 2 });
    expect(s.questions.q1!.status).toBe("dirty");
    expect(displayOptionId(s.questions.q1!)).toBe("A");
    s = run(s, { type: "saveStarted", questionId: "q1" });
    s = run(s, { type: "saveSucceeded", questionId: "q1", optionId: "A", rowVersion: 3 });
    expect(s.questions.q1!.status).toBe("saved");
    expect(displayOptionId(s.questions.q1!)).toBe("A");
  });

  it("clear during saving is kept and flushed after the ack", () => {
    let s = hydratedA();
    s = run(s, { type: "select", questionId: "q1", optionId: "B" });
    s = run(s, { type: "saveStarted", questionId: "q1" });
    s = run(s, { type: "clear", questionId: "q1" });
    expect(displayOptionId(s.questions.q1!)).toBeNull();
    s = run(s, { type: "saveSucceeded", questionId: "q1", optionId: "B", rowVersion: 2 });
    expect(s.questions.q1!.status).toBe("dirty");
    expect(displayOptionId(s.questions.q1!)).toBeNull();
  });

  it("re-selecting the acked value on a settled question stays a no-op", () => {
    const s = hydratedA();
    expect(run(s, { type: "select", questionId: "q1", optionId: "A" })).toBe(s);
  });

  it("clearing an acked answer displays as cleared until saved", () => {
    let s = hydratedA();
    s = run(s, { type: "clear", questionId: "q1" });
    expect(displayOptionId(s.questions.q1!)).toBeNull();
    s = run(s, { type: "saveFailed", questionId: "q1", message: "x" });
    expect(displayOptionId(s.questions.q1!)).toBeNull();
  });
});
