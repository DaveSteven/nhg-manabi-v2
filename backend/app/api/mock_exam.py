"""Strict mock exam (ADR-0019): server-timed Phases, sealed on expiry.

Rules enforced here (the client only displays):

- Time: every Phase run has a server `expires_at`. There is no background
  worker; any request touching a mock session first runs `_advance`, which
  seals every run whose time is up — in order, each next Phase starting at
  the previous one's expiry (the clock never stops while the user is away).
  Sealing submits the saved DRAFT choices formally; no choice = skip
  (skip != wrong). Closing the page is not ending the exam.
- Order: Phases run strictly in sequence; a closed Phase is never reopened or
  editable, early submission does not carry leftover time forward.
- Slots (ADR-0020): a mock has its OWN single in-progress slot
  (`ux_one_active_mock`) and never interacts with practice or Quick Practice
  — starting either leaves a running mock untouched and vice versa. Starting a
  second mock while one is still running is a 409 `mock_in_progress` naming
  the running one (the client offers to continue); `replace_active=true`
  deliberately abandons it.
- Listening (M3): each audio plays ONCE on a server timeline. Pressing play
  records `study_audio_plays.started_at` (idempotent claim); from then on the
  position is `now - started_at` — no rewind, no replay. A refresh resumes at
  the live position; after the duration has elapsed the audio is consumed.
  Transcripts/cues are never part of any mock payload.
  Continuous mode (ADR-0022): when the Phase is a listening Phase (every unit
  carries audio) and the exam has a stored full recording with a known
  duration, the WHOLE Phase plays that one recording continuously on one
  server timeline (`study_phase_audio_plays`). Per-unit clips are then
  withheld from the payload and cannot be started, so no question can be
  replayed on its own. Otherwise the per-unit players above remain.
- Leakage: nothing here returns correct options, explanations or transcripts
  before the LAST Phase is closed. Unit content comes only for the ACTIVE
  Phase and only through the public (answer-free) payload. After completion
  `results` reveals per-question review.
- Statistics: mock answers are formal records but are NOT fed into the
  practice `user_question_progress` cache (ADR-0019 M7: mock and practice
  results stay separate). COMPLETED mocks are listed in 练习历史 and on the
  exam's own mock record list (ADR-0027); abandoned ones never are
  (ADR-0025). Per-unit review (feedback, transcript) opens only once the
  whole exam is completed and is read-only.
- Eligibility (M10): an exam is mockable only when its current published
  release has Phases with a duration and every Unit is conversion-complete.
"""
import json
from datetime import timedelta
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.content import _load_unit_payload, review_release_id
from app.api.practice import (DraftSave, FinalAnswer, _build_results,
                              _build_unit_feedback, _build_unit_transcript,
                              _complete_session, _judge_and_store_unit,
                              _save_draft)
from app.auth import get_current_user_id
from app.db.engine import get_engine

router = APIRouter()

SCORING_METHOD = "mock_phases"


# ------------------------------------------------------------ eligibility ----

# R4: a strict mock must not open when its listening cannot actually be
# played. Per Phase that has audio-bearing units, one of two sources must be
# usable: (a) continuous mode — the Phase is a listening Phase (every unit
# carries audio) AND the exam has a stored, non-corrupt full recording with a
# known positive duration (same conditions as `_phase_audio`); or (b) every
# audio material of every unit in the Phase has a stored, non-corrupt file
# with a known positive duration (what the per-unit player needs). Pre-exam
# check only: network failures during the exam are a separate concern.
_PLAYABLE_ASSET = (
    "EXISTS (SELECT 1 FROM media_assets ma"
    " JOIN media_storage ms ON ms.asset_id = ma.id AND ms.state = 'stored'"
    " WHERE ma.id = m.asset_id AND ma.availability <> 'corrupt'"
    "  AND coalesce(ms.verified_duration_ms, ma.duration_ms) > 0)")
_UNPLAYABLE_LISTENING_SQL = (
    "SELECT 1 FROM release_exam_phases p"
    " WHERE p.release_id = :r"
    " AND EXISTS (SELECT 1 FROM release_phase_units pu"
    "  JOIN release_unit_materials m ON m.release_id = pu.release_id"
    "   AND m.unit_id = pu.unit_id AND m.kind = 'audio'"
    "  WHERE pu.release_id = p.release_id AND pu.phase_id = p.phase_id"
    f"  AND NOT {_PLAYABLE_ASSET})"
    " AND NOT ("
    "  NOT EXISTS (SELECT 1 FROM release_phase_units pu"
    "   WHERE pu.release_id = p.release_id AND pu.phase_id = p.phase_id"
    "    AND NOT EXISTS (SELECT 1 FROM release_unit_materials m"
    "     WHERE m.release_id = pu.release_id AND m.unit_id = pu.unit_id"
    "      AND m.kind = 'audio'))"
    "  AND EXISTS (SELECT 1 FROM release_exam_media em"
    "   JOIN media_assets ma ON ma.id = em.asset_id"
    "    AND ma.availability <> 'corrupt'"
    "   JOIN media_storage ms ON ms.asset_id = em.asset_id"
    "    AND ms.state = 'stored'"
    "   WHERE em.release_id = p.release_id AND em.role = 'full_audio'"
    "    AND coalesce(ms.verified_duration_ms, ma.duration_ms) > 0))"
    " LIMIT 1")


def _plan(conn, exam_id: str) -> dict:
    """Mock plan of the exam's CURRENT published release, or the reason it
    cannot be mocked. Never raises for 'not mockable' (public availability)."""
    head = conn.execute(text(
        "SELECT r.id AS release_id, e.title, e.level"
        " FROM exam_current_releases c"
        " JOIN exam_releases r ON r.id = c.release_id"
        " JOIN exam_catalogs e ON e.id = c.exam_id"
        " WHERE c.exam_id = :e AND r.state = 'published'"),
        {"e": exam_id}).mappings().first()
    if head is None:
        return {"available": False, "reason": "exam_not_found"}
    rid = head["release_id"]
    phases = conn.execute(text(
        "SELECT p.phase_id, p.position, p.title, p.duration_seconds,"
        " p.playback_policy,"
        " (SELECT count(*) FROM release_phase_units pu"
        "  WHERE pu.release_id = p.release_id AND pu.phase_id = p.phase_id)"
        "   AS unit_count,"
        " (SELECT count(*) FROM release_phase_units pu"
        "  JOIN release_questions q ON q.release_id = pu.release_id"
        "   AND q.unit_id = pu.unit_id"
        "  WHERE pu.release_id = p.release_id AND pu.phase_id = p.phase_id)"
        "   AS question_count"
        " FROM release_exam_phases p WHERE p.release_id = :r"
        " ORDER BY p.position"), {"r": rid}).mappings().all()
    plan = {"exam_id": exam_id, "release_id": str(rid), "title": head["title"],
            "level": head["level"],
            "phases": [{
                "phase_id": p["phase_id"], "position": p["position"],
                "title": p["title"], "duration_seconds": p["duration_seconds"],
                "playback_policy": p["playback_policy"],
                "unit_count": p["unit_count"],
                "question_count": p["question_count"]} for p in phases]}
    reason = None
    if not phases:
        reason = "no_phases"
    elif any(p["duration_seconds"] is None for p in phases):
        reason = "phase_without_duration"
    elif any(p["unit_count"] == 0 for p in phases):
        reason = "empty_phase"
    elif conn.execute(text(
            "SELECT 1 FROM release_units u WHERE u.release_id = :r"
            " AND (u.conversion_status <> 'complete'"
            "  OR NOT EXISTS (SELECT 1 FROM release_phase_units pu"
            "   WHERE pu.release_id = u.release_id AND pu.unit_id = u.unit_id))"
            " LIMIT 1"), {"r": rid}).scalar():
        reason = "units_not_ready"
    if reason is None and conn.execute(text(_UNPLAYABLE_LISTENING_SQL),
                                       {"r": rid}).scalar():
        reason = "listening_audio_unavailable"
    plan["available"] = reason is None
    plan["reason"] = reason
    plan["total_seconds"] = (sum(p["duration_seconds"] for p in phases)
                             if reason is None else None)
    return plan


@router.get("/api/exams/{exam_id}/mock")
def get_mock_availability(exam_id: str) -> dict:
    """Public: whether (and how) the exam can be taken as a strict mock.
    Phases only — no content, no answers."""
    with get_engine().connect() as conn:
        plan = _plan(conn, exam_id)
    plan.pop("release_id", None)
    return plan


# ----------------------------------------------------------- state machine ----

def _lock_session(conn, session_id: uuid.UUID, user_id: uuid.UUID) -> dict:
    row = conn.execute(text(
        "SELECT id, state, mock_release_id AS release_id FROM study_sessions"
        " WHERE id = :s AND user_id = :u AND mode = 'mock' FOR UPDATE"),
        {"s": session_id, "u": user_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="mock exam not found")
    return dict(row)


def _start_run(conn, session_id, release_id, phase: dict, started_at) -> None:
    conn.execute(text(
        "INSERT INTO study_phase_runs (id, session_id, release_id, phase_id,"
        " started_at, expires_at)"
        " VALUES (gen_random_uuid(), :s, :r, :p, :t,"
        "  CAST(:t AS timestamptz) + make_interval(secs => :d))"),
        {"s": session_id, "r": release_id, "p": phase["phase_id"],
         "t": started_at, "d": phase["duration_seconds"]})


def _next_phase(conn, release_id, position: int) -> dict | None:
    row = conn.execute(text(
        "SELECT phase_id, duration_seconds FROM release_exam_phases"
        " WHERE release_id = :r AND position > :p ORDER BY position LIMIT 1"),
        {"r": release_id, "p": position}).mappings().first()
    return dict(row) if row else None


def _close_phase(conn, sess: dict, user_id: uuid.UUID, run: dict,
                 answers: dict | None, closed_at) -> None:
    """Formally submit every pending Unit of the Phase, close the run and
    start the next Phase (or complete the exam). `answers` = {session_unit_id:
    {question_id: option_id|None}} from an explicit submit; None = seal from
    the saved drafts (expiry)."""
    units = conn.execute(text(
        "SELECT su.id, su.release_id, su.unit_id FROM study_session_units su"
        " JOIN release_phase_units pu ON pu.release_id = su.release_id"
        "  AND pu.unit_id = su.unit_id AND pu.phase_id = :p"
        " WHERE su.session_id = :s AND su.state = 'pending'"
        " ORDER BY su.position FOR UPDATE OF su"),
        {"s": sess["id"], "p": run["phase_id"]}).mappings().all()
    for u in units:
        if answers is not None:
            amap = answers.get(u["id"], {})
        else:
            amap = {r["question_id"]: r["chosen_option_id"]
                    for r in conn.execute(text(
                        "SELECT question_id, chosen_option_id"
                        " FROM study_answer_drafts"
                        " WHERE session_unit_id = :u"
                        "   AND chosen_option_id IS NOT NULL"),
                        {"u": u["id"]}).mappings()}
        _judge_and_store_unit(conn, u["release_id"], u["unit_id"], u["id"],
                              amap, user_id, refresh_progress=False)
    conn.execute(text(
        "UPDATE study_phase_runs SET closed_at = :t WHERE id = :i"),
        {"t": closed_at, "i": run["id"]})
    pos = conn.execute(text(
        "SELECT position FROM release_exam_phases"
        " WHERE release_id = :r AND phase_id = :p"),
        {"r": sess["release_id"], "p": run["phase_id"]}).scalar()
    nxt = _next_phase(conn, sess["release_id"], pos)
    if nxt is not None:
        _start_run(conn, sess["id"], sess["release_id"], nxt, closed_at)
    else:
        _complete_session(conn, sess["id"], SCORING_METHOD)


def _listening_unstarted(conn, sess: dict, phase_id: str) -> bool:
    """ADR-0024: a continuous-listening Phase whose recording has not been
    started (user still on the confirm page) has no running clock yet."""
    audio = _phase_audio(conn, sess["id"], sess["release_id"], phase_id)
    return audio is not None and audio["state"] == "idle"


def _advance(conn, sess: dict, user_id: uuid.UUID) -> None:
    """Seal every Phase whose server time is up (chained from its expiry)."""
    if sess["state"] != "in_progress":
        return
    while True:
        run = conn.execute(text(
            "SELECT id, phase_id, expires_at, expires_at <= now() AS over"
            " FROM study_phase_runs"
            " WHERE session_id = :s AND closed_at IS NULL"),
            {"s": sess["id"]}).mappings().first()
        if run is None or not run["over"]:
            return
        if _listening_unstarted(conn, sess, run["phase_id"]):
            return          # clock has not started yet (ADR-0024)
        _close_phase(conn, sess, user_id, run, None, run["expires_at"])
        state = conn.execute(text(
            "SELECT state FROM study_sessions WHERE id = :s"),
            {"s": sess["id"]}).scalar()
        if state != "in_progress":
            sess["state"] = state
            return


def _state(conn, session_id: uuid.UUID) -> dict:
    head = conn.execute(text(
        "SELECT s.id, s.state, s.created_at, s.ended_at,"
        " s.mock_release_id AS release_id, r.exam_id, e.title, e.level,"
        " now() AS server_now"
        " FROM study_sessions s"
        " JOIN exam_releases r ON r.id = s.mock_release_id"
        " JOIN exam_catalogs e ON e.id = r.exam_id WHERE s.id = :s"),
        {"s": session_id}).mappings().first()
    runs = {r["phase_id"]: r for r in conn.execute(text(
        "SELECT phase_id, started_at, expires_at, closed_at"
        " FROM study_phase_runs WHERE session_id = :s"),
        {"s": session_id}).mappings()}
    phases_rows = conn.execute(text(
        "SELECT p.phase_id, p.position, p.title, p.duration_seconds,"
        " p.playback_policy,"
        " (SELECT count(*) FROM release_phase_units pu"
        "  WHERE pu.release_id = p.release_id AND pu.phase_id = p.phase_id)"
        "   AS unit_count"
        " FROM release_exam_phases p WHERE p.release_id = :r"
        " ORDER BY p.position"), {"r": head["release_id"]}).mappings().all()
    now = head["server_now"]
    phases = []
    active_id = None
    for p in phases_rows:
        run = runs.get(p["phase_id"])
        if run is None:
            status = "upcoming"
        elif run["closed_at"] is not None:
            status = "closed"
        elif head["state"] == "in_progress":
            status = "active"
            active_id = p["phase_id"]
        else:
            status = "closed" if head["state"] == "completed" else "upcoming"
        entry = {"phase_id": p["phase_id"], "position": p["position"],
                 "title": p["title"], "duration_seconds": p["duration_seconds"],
                 "playback_policy": p["playback_policy"],
                 "unit_count": p["unit_count"], "status": status,
                 "started_at": None, "expires_at": None,
                 "remaining_seconds": None}
        if status == "active":
            started, expires = run["started_at"], run["expires_at"]
            if _listening_unstarted(conn, {"id": session_id,
                                           "release_id": head["release_id"]},
                                    p["phase_id"]):
                # clock not started: report the full, untouched duration
                started, expires = now, now + timedelta(seconds=p["duration_seconds"])
            entry["started_at"] = started.isoformat()
            entry["expires_at"] = expires.isoformat()
            entry["remaining_seconds"] = max(
                0, int((expires - now).total_seconds()))
        phases.append(entry)
    active_units = []
    if active_id is not None and head["state"] == "in_progress":
        active_units = [{
            "session_unit_id": str(u["id"]), "unit_id": u["unit_id"],
            "position": u["position"], "state": u["state"],
        } for u in conn.execute(text(
            "SELECT su.id, su.unit_id, su.position, su.state"
            " FROM study_session_units su"
            " JOIN release_phase_units pu ON pu.release_id = su.release_id"
            "  AND pu.unit_id = su.unit_id AND pu.phase_id = :p"
            " WHERE su.session_id = :s ORDER BY su.position"),
            {"p": active_id, "s": session_id}).mappings()]
    return {
        "id": str(head["id"]), "mode": "mock", "state": head["state"],
        "exam_id": head["exam_id"], "exam_title": head["title"],
        "level": head["level"], "release_id": str(head["release_id"]),
        "created_at": head["created_at"].isoformat(),
        "ended_at": head["ended_at"].isoformat() if head["ended_at"] else None,
        "server_now": now.isoformat(),
        "active_phase_id": active_id,
        "phases": phases, "active_units": active_units,
        "results_available": head["state"] == "completed",
    }



# --------------------------------------------------------------- listening ----

def _audio_status(conn, session_unit_id, release_id, unit_id: str,
                  only_material: str | None = None) -> list[dict]:
    """Per audio material of a unit: idle / playing (live position) / ended.
    Unknown duration + already started => ended (never guessed as replayable)."""
    rows = conn.execute(text(
        "SELECT m.material_id, m.asset_id,"
        " coalesce(ms.verified_duration_ms, ma.duration_ms) AS duration_ms,"
        " p.started_at,"
        " (extract(epoch FROM (now() - p.started_at)) * 1000)::bigint AS elapsed_ms"
        " FROM release_unit_materials m"
        " LEFT JOIN media_assets ma ON ma.id = m.asset_id"
        " LEFT JOIN media_storage ms ON ms.asset_id = m.asset_id"
        "  AND ms.state = 'stored'"
        " LEFT JOIN study_audio_plays p ON p.session_unit_id = :su"
        "  AND p.material_id = m.material_id"
        " WHERE m.release_id = :r AND m.unit_id = :u AND m.kind = 'audio'"
        "  AND (CAST(:mid AS text) IS NULL OR m.material_id = :mid)"
        " ORDER BY m.position"),
        {"su": session_unit_id, "r": release_id, "u": unit_id,
         "mid": only_material}).mappings().all()
    out = []
    for r in rows:
        dur = r["duration_ms"]
        if r["started_at"] is None:
            state, pos = "idle", 0
        elif dur is None or r["elapsed_ms"] >= dur:
            state, pos = "ended", dur
        else:
            state, pos = "playing", int(r["elapsed_ms"])
        out.append({"material_id": r["material_id"], "state": state,
                    "position_ms": pos, "duration_ms": dur})
    return out


def _phase_audio(conn, session_id, release_id, phase_id) -> dict | None:
    """Continuous listening of a Phase (ADR-0022), or None when the Phase is
    not a listening Phase or the exam has no usable full recording (then the
    per-unit players apply). Status: idle / playing (live) / ended."""
    if phase_id is None:
        return None
    row = conn.execute(text(
        "SELECT em.asset_id,"
        " coalesce(ms.verified_duration_ms, ma.duration_ms) AS duration_ms,"
        " pa.started_at,"
        " (extract(epoch FROM (now() - pa.started_at)) * 1000)::bigint AS elapsed_ms"
        " FROM release_exam_media em"
        " JOIN media_assets ma ON ma.id = em.asset_id"
        "  AND ma.availability <> 'corrupt'"
        " JOIN media_storage ms ON ms.asset_id = em.asset_id AND ms.state = 'stored'"
        " LEFT JOIN study_phase_audio_plays pa ON pa.session_id = :s"
        "  AND pa.phase_id = :p"
        " WHERE em.release_id = :r AND em.role = 'full_audio'"
        "  AND coalesce(ms.verified_duration_ms, ma.duration_ms) > 0"
        # a listening Phase: it has units and every one of them carries audio
        "  AND EXISTS (SELECT 1 FROM release_phase_units pu"
        "   WHERE pu.release_id = :r AND pu.phase_id = :p)"
        "  AND NOT EXISTS (SELECT 1 FROM release_phase_units pu"
        "   WHERE pu.release_id = :r AND pu.phase_id = :p AND NOT EXISTS ("
        "    SELECT 1 FROM release_unit_materials m WHERE m.release_id = :r"
        "     AND m.unit_id = pu.unit_id AND m.kind = 'audio'))"
        " ORDER BY em.asset_id LIMIT 1"),
        {"s": session_id, "r": release_id, "p": phase_id}).mappings().first()
    if row is None:
        return None
    dur = int(row["duration_ms"])
    if row["started_at"] is None:
        state, pos = "idle", 0
    elif row["elapsed_ms"] >= dur:
        state, pos = "ended", dur
    else:
        state, pos = "playing", int(row["elapsed_ms"])
    return {"asset_id": row["asset_id"], "state": state,
            "position_ms": pos, "duration_ms": dur}


def _active_phase(conn, session_id) -> str | None:
    return conn.execute(text(
        "SELECT phase_id FROM study_phase_runs"
        " WHERE session_id = :s AND closed_at IS NULL"),
        {"s": session_id}).scalar()


# -------------------------------------------------------------------- API ----

class MockCreate(BaseModel):
    exam_id: str
    replace_active: bool = False   # explicit consent to abandon a running mock


@router.post("/api/mock-exams", status_code=201)
def create_mock_exam(body: MockCreate,
                     user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Start a strict mock of the exam's current release. Independent of
    practice; a running mock must be continued or explicitly replaced."""
    for attempt in (1, 2):
        try:
            return _create(body.exam_id, user_id, body.replace_active)
        except IntegrityError:
            if attempt == 2:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "session_replace_conflict",
                            "message": "concurrent start; retry"})
    raise AssertionError("unreachable")


def _create(exam_id: str, user_id: uuid.UUID, replace_active: bool) -> dict:
    with get_engine().begin() as conn:
        plan = _plan(conn, exam_id)
        if not plan["available"]:
            raise HTTPException(
                status_code=422,
                detail={"code": "mock_not_available",
                        "message": "this exam cannot be taken as a mock",
                        "reason": plan["reason"]})
        rid = uuid.UUID(plan["release_id"])
        running = conn.execute(text(
            "SELECT id FROM study_sessions WHERE user_id = :u"
            " AND mode = 'mock' AND state = 'in_progress' FOR UPDATE"),
            {"u": user_id}).scalar()
        if running is not None:
            # a run whose time is up is already over: seal it first
            _owned_advanced(conn, running, user_id)
            running = conn.execute(text(
                "SELECT s.id, r.exam_id FROM study_sessions s"
                " JOIN exam_releases r ON r.id = s.mock_release_id"
                " WHERE s.id = :i AND s.state = 'in_progress'"),
                {"i": running}).mappings().first()
        if running is not None:
            if not replace_active:
                raise HTTPException(
                    status_code=409,
                    detail={"code": "mock_in_progress",
                            "message": "a mock exam is already in progress",
                            "session_id": str(running["id"]),
                            "exam_id": running["exam_id"]})
            conn.execute(text(
                "UPDATE study_sessions SET state = 'abandoned',"
                " ended_at = now(), version = version + 1"
                " WHERE id = :i"), {"i": running["id"]})
        sid = conn.execute(text(
            "INSERT INTO study_sessions (id, user_id, mode, feedback_mode,"
            " state, mock_release_id, config)"
            " VALUES (gen_random_uuid(), :u, 'mock', 'end', 'in_progress',"
            " :r, CAST(:cfg AS jsonb)) RETURNING id"),
            {"u": user_id, "r": rid, "cfg": json.dumps({
                "mock": {"exam_id": exam_id,
                         "phases": [p["phase_id"] for p in plan["phases"]]}})
             }).scalar()
        units = conn.execute(text(
            "SELECT pu.unit_id FROM release_phase_units pu"
            " JOIN release_exam_phases p ON p.release_id = pu.release_id"
            "  AND p.phase_id = pu.phase_id"
            " WHERE pu.release_id = :r ORDER BY p.position, pu.position"),
            {"r": rid}).scalars().all()
        for pos, uid in enumerate(units, start=1):
            conn.execute(text(
                "INSERT INTO study_session_units (id, session_id, release_id,"
                " unit_id, position, state)"
                " VALUES (gen_random_uuid(), :s, :r, :u, :p, 'pending')"),
                {"s": sid, "r": rid, "u": uid, "p": pos})
        first = plan["phases"][0]
        _start_run(conn, sid, rid, first, conn.execute(
            text("SELECT now()")).scalar())
        return _state(conn, sid)


def _owned_advanced(conn, session_id, user_id) -> dict:
    sess = _lock_session(conn, session_id, user_id)
    _advance(conn, sess, user_id)
    return sess


@router.get("/api/mock-exams/current")
def get_current_mock(user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    with get_engine().begin() as conn:
        sid = conn.execute(text(
            "SELECT id FROM study_sessions WHERE user_id = :u"
            " AND mode = 'mock' AND state = 'in_progress'"),
            {"u": user_id}).scalar()
        if sid is None:
            raise HTTPException(status_code=404, detail="no active mock exam")
        _owned_advanced(conn, sid, user_id)
        return _state(conn, sid)


@router.post("/api/mock-exams/{session_id}/abandon")
def abandon_mock_exam(session_id: uuid.UUID,
                      user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Give the exam up (no score). Submitted phases keep their answers.
    Idempotent for an already abandoned exam; a completed one cannot be."""
    with get_engine().begin() as conn:
        _owned_advanced(conn, session_id, user_id)  # ownership/expiry check
        cur = conn.execute(text(
            "SELECT state FROM study_sessions WHERE id = :s"),
            {"s": session_id}).scalar()
        if cur == "completed":
            raise HTTPException(
                status_code=409,
                detail={"code": "mock_completed",
                        "message": "a completed exam cannot be abandoned"})
        if cur == "in_progress":
            conn.execute(text(
                "UPDATE study_sessions SET state = 'abandoned', ended_at = now(),"
                " version = version + 1 WHERE id = :s"), {"s": session_id})
        return _state(conn, session_id)


@router.get("/api/mock-exams/{session_id}")
def get_mock_exam(session_id: uuid.UUID,
                  user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Authoritative state incl. server clock; reading it also seals any
    expired Phase, so a refresh/reconnect can never extend the time."""
    with get_engine().begin() as conn:
        _owned_advanced(conn, session_id, user_id)
        return _state(conn, session_id)


def _active_unit(conn, sess: dict, session_id, session_unit_id) -> dict:
    if sess["state"] != "in_progress":
        raise HTTPException(
            status_code=409,
            detail={"code": "session_not_active",
                    "message": "the mock exam is no longer in progress"})
    unit = conn.execute(text(
        "SELECT su.id, su.release_id, su.unit_id, su.state"
        " FROM study_session_units su"
        " JOIN release_phase_units pu ON pu.release_id = su.release_id"
        "  AND pu.unit_id = su.unit_id"
        " JOIN study_phase_runs pr ON pr.session_id = su.session_id"
        "  AND pr.phase_id = pu.phase_id AND pr.closed_at IS NULL"
        " WHERE su.session_id = :s AND su.id = :u"),
        {"s": session_id, "u": session_unit_id}).mappings().first()
    if unit is None:
        # either not this session's unit, or its Phase is not the active one;
        # one response so a future Phase's content is never confirmed
        raise HTTPException(
            status_code=409,
            detail={"code": "unit_not_in_active_phase",
                    "message": "this unit is not available right now"})
    return dict(unit)


@router.get("/api/mock-exams/{session_id}/units/{session_unit_id}")
def get_mock_unit(session_id: uuid.UUID, session_unit_id: uuid.UUID,
                  user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Answer-free Unit content, only while its Phase is the active one."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        unit = _active_unit(conn, sess, session_id, session_unit_id)
        payload = _load_unit_payload(conn, str(unit["release_id"]),
                                     unit["unit_id"], include_private=False)
    payload["session_unit_id"] = str(session_unit_id)
    return payload


@router.get("/api/mock-exams/{session_id}/content")
def get_mock_phase_content(
        session_id: uuid.UUID,
        user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Answer-free content of EVERY unit of the ACTIVE Phase in one call
    (what the exam page renders), each tagged with its 大题 (layer) so the
    answer sheet can group by the paper's own structure."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        if sess["state"] != "in_progress":
            raise HTTPException(
                status_code=409,
                detail={"code": "session_not_active",
                        "message": "the mock exam is no longer in progress"})
        phase_id = _active_phase(conn, session_id)
        phase_audio = _phase_audio(conn, session_id, sess["release_id"], phase_id)
        rows = conn.execute(text(
            "SELECT su.id, su.release_id, su.unit_id, su.state,"
            " l.layer_id, l.display_label, l.position AS layer_position,"
            " sec.subject, sec.title AS section_title,"
            " qt.label_zh AS question_type_label"
            " FROM study_session_units su"
            " JOIN release_phase_units pu ON pu.release_id = su.release_id"
            "  AND pu.unit_id = su.unit_id AND pu.phase_id = :p"
            " JOIN release_units u ON u.release_id = su.release_id"
            "  AND u.unit_id = su.unit_id"
            " JOIN release_layers l ON l.release_id = u.release_id"
            "  AND l.layer_id = u.layer_id"
            " JOIN release_sections sec ON sec.release_id = l.release_id"
            "  AND sec.section_id = l.section_id"
            " LEFT JOIN question_types qt ON qt.id = l.question_type_id"
            " WHERE su.session_id = :s ORDER BY su.position"),
            {"p": phase_id, "s": session_id}).mappings().all()
        units = []
        for r in rows:
            payload = _load_unit_payload(conn, str(r["release_id"]),
                                         r["unit_id"], include_private=False)
            payload["session_unit_id"] = str(r["id"])
            payload["session_unit_state"] = r["state"]
            if phase_audio is not None:
                # continuous mode: the per-question clips are not offered
                payload["materials"] = [m for m in payload["materials"]
                                        if m.get("kind") != "audio"]
                payload["audio"] = []
            else:
                payload["audio"] = _audio_status(conn, r["id"], r["release_id"],
                                                 r["unit_id"])
            payload["layer"] = {
                "layer_id": r["layer_id"], "label": r["display_label"],
                "position": r["layer_position"], "subject": r["subject"],
                "section_title": r["section_title"],
                "question_type_label": r["question_type_label"]}
            units.append(payload)
    return {"phase_id": phase_id, "phase_audio": phase_audio, "units": units}


@router.post("/api/mock-exams/{session_id}/phases/{phase_id}/audio/start")
def start_mock_phase_audio(session_id: uuid.UUID, phase_id: str,
                           user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """「开始听力考试」: claim the one continuous playback of the Phase's full
    recording. Idempotent — a refresh / retry / second tab only reports the
    live position, never restarts. Only the ACTIVE Phase can be started."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        if sess["state"] != "in_progress" or _active_phase(conn, session_id) != phase_id:
            raise HTTPException(
                status_code=409,
                detail={"code": "phase_not_active",
                        "message": "this phase is not in progress"})
        audio = _phase_audio(conn, session_id, sess["release_id"], phase_id)
        if audio is None:
            raise HTTPException(status_code=404, detail="no continuous audio")
        claimed = conn.execute(text(
            "INSERT INTO study_phase_audio_plays (session_id, phase_id, asset_id)"
            " VALUES (:s, :p, :a) ON CONFLICT DO NOTHING"),
            {"s": session_id, "p": phase_id, "a": audio["asset_id"]}).rowcount
        if claimed:
            # ADR-0024: the Phase clock starts when listening is confirmed
            conn.execute(text(
                "UPDATE study_phase_runs SET started_at = now(),"
                " expires_at = now() + make_interval(secs => ("
                "  SELECT duration_seconds FROM release_exam_phases"
                "  WHERE release_id = :r AND phase_id = :p))"
                " WHERE session_id = :s AND phase_id = :p AND closed_at IS NULL"),
                {"s": session_id, "p": phase_id, "r": sess["release_id"]})
        return _phase_audio(conn, session_id, sess["release_id"], phase_id)


@router.post("/api/mock-exams/{session_id}/units/{session_unit_id}/audio/{material_id}/start")
def start_mock_audio(session_id: uuid.UUID, session_unit_id: uuid.UUID,
                     material_id: str,
                     user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Claim the one playback of an audio material. Idempotent: the first call
    stamps the server start time; later calls (refresh, retry, a second tab)
    just report the live position — they never restart the audio."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        unit = _active_unit(conn, sess, session_id, session_unit_id)
        if _phase_audio(conn, session_id, sess["release_id"],
                        _active_phase(conn, session_id)) is not None:
            # continuous mode: a single question's clip can never be played
            raise HTTPException(
                status_code=409,
                detail={"code": "continuous_audio",
                        "message": "this listening phase plays continuously"})
        if not _audio_status(conn, session_unit_id, unit["release_id"],
                             unit["unit_id"], material_id):
            raise HTTPException(status_code=404, detail="audio not found")
        if not conn.execute(text(
                "SELECT 1 FROM release_unit_materials m"
                " WHERE m.release_id = :r AND m.unit_id = :u"
                "  AND m.material_id = :mid AND m.kind = 'audio'"
                f" AND {_PLAYABLE_ASSET}"),
                {"r": unit["release_id"], "u": unit["unit_id"],
                 "mid": material_id}).scalar():
            # never register a play (and burn the one-shot) for a file that
            # is missing / corrupt / of unknown length
            raise HTTPException(
                status_code=409,
                detail={"code": "audio_unavailable",
                        "message": "this recording cannot be played"})
        conn.execute(text(
            "INSERT INTO study_audio_plays (session_unit_id, material_id)"
            " VALUES (:su, :m) ON CONFLICT DO NOTHING"),
            {"su": session_unit_id, "m": material_id})
        return _audio_status(conn, session_unit_id, unit["release_id"],
                             unit["unit_id"], material_id)[0]


@router.put("/api/mock-exams/{session_id}/units/{session_unit_id}/drafts")
def save_mock_draft(session_id: uuid.UUID, session_unit_id: uuid.UUID,
                    body: DraftSave,
                    user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        unit = _active_unit(conn, sess, session_id, session_unit_id)
        return _save_draft(conn, unit, session_unit_id, body)


@router.get("/api/mock-exams/{session_id}/drafts")
def list_mock_drafts(session_id: uuid.UUID,
                     user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Refresh-restore: drafts of the ACTIVE Phase only (closed Phases are
    final and never editable)."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        rows = []
        if sess["state"] == "in_progress":
            rows = conn.execute(text(
                "SELECT su.id AS session_unit_id, su.unit_id, su.position,"
                " d.question_id, d.chosen_option_id, d.row_version,"
                " d.updated_at FROM study_answer_drafts d"
                " JOIN study_session_units su ON su.id = d.session_unit_id"
                " JOIN release_phase_units pu ON pu.release_id = su.release_id"
                "  AND pu.unit_id = su.unit_id"
                " JOIN study_phase_runs pr ON pr.session_id = su.session_id"
                "  AND pr.phase_id = pu.phase_id AND pr.closed_at IS NULL"
                " WHERE su.session_id = :s ORDER BY su.position, d.question_id"),
                {"s": session_id}).mappings().all()
    return {"drafts": [{
        "session_unit_id": str(r["session_unit_id"]), "unit_id": r["unit_id"],
        "unit_position": r["position"], "question_id": r["question_id"],
        "chosen_option_id": r["chosen_option_id"],
        "row_version": r["row_version"],
        "updated_at": r["updated_at"].isoformat()} for r in rows]}


class PhaseSubmit(BaseModel):
    answers: list[FinalAnswer]  # questions absent = skip


@router.post("/api/mock-exams/{session_id}/phases/{phase_id}/submit")
def submit_mock_phase(session_id: uuid.UUID, phase_id: str, body: PhaseSubmit,
                      user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Formally submit (close) one Phase. The Phase is named in the path so a
    double-click or retry can never close the NEXT Phase: a Phase that is
    already closed answers idempotently with the current state."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        run = conn.execute(text(
            "SELECT id, phase_id, closed_at FROM study_phase_runs"
            " WHERE session_id = :s AND phase_id = :p"),
            {"s": session_id, "p": phase_id}).mappings().first()
        known = conn.execute(text(
            "SELECT 1 FROM release_exam_phases"
            " WHERE release_id = :r AND phase_id = :p"),
            {"r": sess["release_id"], "p": phase_id}).scalar()
        if not known:
            raise HTTPException(status_code=404, detail="phase not found")
        if run is None:
            raise HTTPException(
                status_code=409,
                detail={"code": "phase_not_started",
                        "message": "this phase has not started yet"})
        if run["closed_at"] is not None:
            payload = _state(conn, session_id)
            payload["idempotent"] = True
            return payload
        if sess["state"] != "in_progress":     # e.g. replaced (abandoned)
            raise HTTPException(
                status_code=409,
                detail={"code": "session_not_active",
                        "message": "the mock exam is no longer in progress"})

        allowed = set(conn.execute(text(
            "SELECT su.id FROM study_session_units su"
            " JOIN release_phase_units pu ON pu.release_id = su.release_id"
            "  AND pu.unit_id = su.unit_id AND pu.phase_id = :p"
            " WHERE su.session_id = :s"),
            {"p": phase_id, "s": session_id}).scalars())
        answers: dict = {}
        for a in body.answers:
            if a.session_unit_id not in allowed:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "session_unit_not_in_phase",
                            "message": "answer references a unit outside this"
                                       " phase",
                            "session_unit_id": str(a.session_unit_id)})
            answers.setdefault(a.session_unit_id, {})[a.question_id] = \
                a.chosen_option_id
        now = conn.execute(text("SELECT now()")).scalar()
        _close_phase(conn, sess, user_id, dict(run), answers, now)
        _advance(conn, {**sess, "state": conn.execute(text(
            "SELECT state FROM study_sessions WHERE id = :s"),
            {"s": session_id}).scalar()}, user_id)
        payload = _state(conn, session_id)
        payload["idempotent"] = False
        return payload


@router.get("/api/mock-exams/{session_id}/results")
def get_mock_results(session_id: uuid.UUID,
                     user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Result + per-question review, ONLY after the last Phase is closed.
    Per-Phase / per-subject correct counts and accuracy; no converted scores."""
    with get_engine().begin() as conn:
        sess = _owned_advanced(conn, session_id, user_id)
        if sess["state"] != "completed":
            raise HTTPException(
                status_code=409,
                detail={"code": "mock_not_finished",
                        "message": "results are available after the last"
                                   " phase is closed"})
        payload = _build_results(conn, session_id)
        rows = conn.execute(text(
            "SELECT p.phase_id, p.position, p.title,"
            " count(*) FILTER (WHERE sa.is_correct IS TRUE) AS correct,"
            " count(*) FILTER (WHERE sa.is_correct IS FALSE) AS wrong,"
            " count(*) FILTER (WHERE sa.is_correct IS NULL) AS skipped,"
            " count(*) AS total"
            " FROM study_submitted_answers sa"
            " JOIN study_session_units su ON su.id = sa.session_unit_id"
            " JOIN release_phase_units pu ON pu.release_id = su.release_id"
            "  AND pu.unit_id = su.unit_id"
            " JOIN release_exam_phases p ON p.release_id = pu.release_id"
            "  AND p.phase_id = pu.phase_id"
            " WHERE su.session_id = :s"
            " GROUP BY p.phase_id, p.position, p.title ORDER BY p.position"),
            {"s": session_id}).mappings().all()
        subj = conn.execute(text(
            "SELECT qt.subject,"
            " count(*) FILTER (WHERE sa.is_correct IS TRUE) AS correct,"
            " count(*) FILTER (WHERE sa.is_correct IS FALSE) AS wrong,"
            " count(*) FILTER (WHERE sa.is_correct IS NULL) AS skipped,"
            " count(*) AS total"
            " FROM study_submitted_answers sa"
            " JOIN study_session_units su ON su.id = sa.session_unit_id"
            " JOIN release_questions q ON q.release_id = sa.release_id"
            "  AND q.question_id = sa.question_id"
            " JOIN question_types qt ON qt.id = q.question_type_id"
            " WHERE su.session_id = :s GROUP BY qt.subject ORDER BY qt.subject"),
            {"s": session_id}).mappings().all()

    def fold(r) -> dict:
        c, w = int(r["correct"]), int(r["wrong"])
        return {"correct": c, "wrong": w, "skipped": int(r["skipped"]),
                "total": int(r["total"]),
                "answered_accuracy": round(c / (c + w), 4) if c + w else None}

    with get_engine().connect() as conn:
            extra = conn.execute(text(
                "SELECT sa.question_id, su.id AS session_unit_id, p.phase_id,"
                " qt.subject, qt.label_zh"
                " FROM study_submitted_answers sa"
                " JOIN study_session_units su ON su.id = sa.session_unit_id"
                " JOIN release_phase_units pu ON pu.release_id = su.release_id"
                "  AND pu.unit_id = su.unit_id"
                " JOIN release_exam_phases p ON p.release_id = pu.release_id"
                "  AND p.phase_id = pu.phase_id"
                " JOIN release_questions q ON q.release_id = sa.release_id"
                "  AND q.question_id = sa.question_id"
                " JOIN question_types qt ON qt.id = q.question_type_id"
                " WHERE su.session_id = :s"), {"s": session_id}).mappings().all()
            head = conn.execute(text(
                "SELECT r.exam_id, e.title, e.level, s.created_at,"
                " (SELECT COALESCE(SUM(LEAST(EXTRACT(EPOCH FROM"
                "   (pr.closed_at - pr.started_at)), p.duration_seconds)), 0)"
                "  FROM study_phase_runs pr JOIN release_exam_phases p"
                "   ON p.release_id = s.mock_release_id AND p.phase_id = pr.phase_id"
                "  WHERE pr.session_id = s.id AND pr.closed_at IS NOT NULL)"
                "  AS used_seconds"
                " FROM study_sessions s JOIN exam_releases r ON r.id = s.mock_release_id"
                " JOIN exam_catalogs e ON e.id = r.exam_id WHERE s.id = :s"),
                {"s": session_id}).mappings().first()

    # content (and question-type names) come from the revision (ADR-0039)
    with get_engine().connect() as conn:
        shown = review_release_id(conn, sess["release_id"])
        labels = dict(conn.execute(text(
            "SELECT q.question_id, qt.label_zh FROM release_questions q"
            " JOIN question_types qt ON qt.id = q.question_type_id"
            " WHERE q.release_id = :r"), {"r": shown}).all())
    meta = {e["question_id"]: e for e in extra}
    for q in payload["questions"]:
        e = meta[q["question_id"]]
        q["session_unit_id"] = str(e["session_unit_id"])
        q["phase_id"] = e["phase_id"]
        q["subject"] = e["subject"]
        q["question_type_label"] = labels.get(q["question_id"], e["label_zh"])
    payload["exam_id"] = head["exam_id"]
    payload["exam_title"] = head["title"]
    payload["level"] = head["level"]
    payload["started_at"] = head["created_at"].isoformat()
    payload["duration_seconds"] = int(head["used_seconds"] or 0)
    payload["session_id"] = str(session_id)
    payload["release_id"] = str(shown)
    payload["phases"] = [{"phase_id": r["phase_id"], "title": r["title"],
                          **fold(r)} for r in rows]
    payload["subjects"] = [{"subject": r["subject"], **fold(r)} for r in subj]
    return payload


# ------------------------------------------------------------------ review ----

def _completed_unit(conn, session_id, session_unit_id, user_id) -> dict:
    """Read-only review gate: own, COMPLETED mock only (after `_advance`, so a
    run-out clock completes it first). Anything earlier is 409; the unit must
    belong to the session. Nothing here writes."""
    sess = _owned_advanced(conn, session_id, user_id)
    if sess["state"] != "completed":
        raise HTTPException(
            status_code=409,
            detail={"code": "mock_not_finished",
                    "message": "review opens after the last phase is closed"})
    unit = conn.execute(text(
        "SELECT id, release_id, unit_id FROM study_session_units"
        " WHERE session_id = :s AND id = :u"),
        {"s": session_id, "u": session_unit_id}).mappings().first()
    if unit is None:
        raise HTTPException(status_code=404, detail="session unit not found")
    return dict(unit)


@router.get("/api/mock-exams/{session_id}/units/{session_unit_id}/feedback")
def get_mock_unit_feedback(
        session_id: uuid.UUID, session_unit_id: uuid.UUID,
        user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Correct answers + explanations of one unit, completed mock only."""
    with get_engine().begin() as conn:
        unit = _completed_unit(conn, session_id, session_unit_id, user_id)
        payload = _build_unit_feedback(
            conn, review_release_id(conn, unit["release_id"]),
            unit["unit_id"], session_unit_id)
    payload["feedback_mode"] = "end"
    return payload


@router.get("/api/mock-exams/{session_id}/units/{session_unit_id}/transcript")
def get_mock_unit_transcript(
        session_id: uuid.UUID, session_unit_id: uuid.UUID,
        user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """Listening transcript of one unit, completed mock only (same reveal
    rule as results: never while any phase can still be answered)."""
    with get_engine().begin() as conn:
        unit = _completed_unit(conn, session_id, session_unit_id, user_id)
        release_id = review_release_id(conn, unit["release_id"])
        body = _build_unit_transcript(conn, release_id, unit["unit_id"])
    return {"session_unit_id": str(session_unit_id), "unit_id": unit["unit_id"],
            "release_id": str(release_id), "feedback_mode": "end",
            **body}


@router.get("/api/exams/{exam_id}/mock-results")
def list_exam_mock_results(
        exam_id: str,
        user_id: uuid.UUID = Depends(get_current_user_id)) -> dict:
    """The caller's own COMPLETED mocks of this exam, newest first. Every
    attempt is its own record (a new exam never overwrites an old one)."""
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            "SELECT s.id, res.finished_at, res.correct_count, res.wrong_count,"
            " res.skipped_count, res.total_count"
            " FROM study_sessions s"
            " JOIN exam_releases r ON r.id = s.mock_release_id"
            " JOIN study_results res ON res.session_id = s.id"
            " WHERE s.user_id = :u AND s.mode = 'mock' AND s.state = 'completed'"
            "  AND r.exam_id = :e ORDER BY res.finished_at DESC, s.id"),
            {"u": user_id, "e": exam_id}).mappings().all()
    items = []
    for r in rows:
        c, w = int(r["correct_count"]), int(r["wrong_count"])
        items.append({
            "session_id": str(r["id"]),
            "finished_at": r["finished_at"].isoformat(),
            "correct": c, "wrong": w, "skipped": int(r["skipped_count"]),
            "total": int(r["total_count"]),
            "answered_accuracy": round(c / (c + w), 4) if c + w else None})
    return {"exam_id": exam_id, "items": items}
