"""ADR-0039: finished sessions review the exam's revised content, as long as
questions, options and correct answers are unchanged. Judging never moves."""
import copy
import os
import tempfile
from pathlib import Path

import pytest

from conftest import CLOZE_UNIT, PACKAGE_ID, SINGLE_UNIT
from importer_fixture import make_provenance, make_records, write_zip
from test_mock_exam import add_phases, start, submit_phase
from test_study_flow import (Q1, Q2, Q3, USER_A, auth, create_session,
                             make_client, submit, unit_id_map)

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="DATABASE_URL not set; requires migrated PostgreSQL")

MARK = "【改訂版】"


@pytest.fixture(autouse=True)
def _study_isolation(clean_study):
    """Wipe the study domain around each test."""


def publish_revision(pg_engine, change_key: bool = False) -> str:
    from app.importer.reader import load_archive
    from app.importer.staging import stage_package
    from app.publisher import auto_publish_package

    records = copy.deepcopy(make_records())
    for e in records["explanations.jsonl"]:
        e["content"]["blocks"][0]["children"][0]["text"] = MARK
    if change_key:
        key = next(k for k in records["answer_keys.private.jsonl"]
                   if k["question_id"] == Q3)
        key["correct_option_ids"] = [f"{Q3}-o1"]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "rev.zip")
        write_zip(records, make_provenance(), path)
        stage_package(pg_engine, load_archive(Path(path))[0])
    return auto_publish_package(pg_engine, PACKAGE_ID)["release_id"]


def play(client, release_id, finish=True):
    session = create_session(client, USER_A, release_id,
                             [CLOZE_UNIT, SINGLE_UNIT])
    suids = unit_id_map(session)
    sid = session["id"]
    assert submit(client, USER_A, sid, suids[CLOZE_UNIT],
                  [(Q1, f"{Q1}-o2"), (Q2, f"{Q2}-o1")]).status_code == 200
    if finish:
        assert submit(client, USER_A, sid, suids[SINGLE_UNIT],
                      [(Q3, f"{Q3}-o3")]).status_code == 200
        done = client.post(f"/api/practice/sessions/{sid}/finish",
                           headers=auth(USER_A))
        assert done.status_code == 200, done.text
    return sid, suids


def review(client, sid, suids):
    base = f"/api/practice/sessions/{sid}"
    session = client.get(base, headers=auth(USER_A)).json()
    feedback = client.get(f"{base}/units/{suids[CLOZE_UNIT]}/feedback",
                          headers=auth(USER_A)).json()
    return session, feedback


@requires_db
def test_finished_session_reviews_the_revision(pg_engine, published_release,
                                               monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    sid, suids = play(client, published_release)
    revised = publish_revision(pg_engine)

    session, feedback = review(client, sid, suids)

    assert session["state"] == "completed"
    assert {u["release_id"] for u in session["units"]} == {revised}
    assert feedback["release_id"] == revised
    assert MARK in str(feedback)
    # the formal answers are the stored ones
    assert [q["is_correct"] for q in feedback["questions"]] == [True, True]


@requires_db
def test_running_session_keeps_its_release(pg_engine, published_release,
                                           monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    sid, suids = play(client, published_release, finish=False)
    publish_revision(pg_engine)

    session, feedback = review(client, sid, suids)

    assert {u["release_id"] for u in session["units"]} == {str(published_release)}
    assert feedback["release_id"] == str(published_release)
    assert MARK not in str(feedback)


@requires_db
def test_changed_answer_key_keeps_the_original(pg_engine, published_release,
                                               monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    sid, suids = play(client, published_release)
    publish_revision(pg_engine, change_key=True)

    session, feedback = review(client, sid, suids)

    assert {u["release_id"] for u in session["units"]} == {str(published_release)}
    assert MARK not in str(feedback)


@requires_db
def test_completed_mock_reviews_the_revision(pg_engine, published_release,
                                             monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    add_phases(pg_engine, published_release)
    sid = start(client)["id"]
    for phase in ("p1", "p2"):
        assert submit_phase(client, sid, phase, []).status_code == 200
    revised = publish_revision(pg_engine)

    base = f"/api/mock-exams/{sid}"
    results = client.get(f"{base}/results", headers=auth(USER_A)).json()
    assert results["release_id"] == revised
    assert results["skipped_count"] == 3  # stored judging untouched
    suid = results["questions"][0]["session_unit_id"]
    feedback = client.get(f"{base}/units/{suid}/feedback",
                          headers=auth(USER_A)).json()
    assert feedback["release_id"] == revised and MARK in str(feedback)
    transcript = client.get(f"{base}/units/{suid}/transcript",
                            headers=auth(USER_A)).json()
    assert transcript["release_id"] == revised
