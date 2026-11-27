"""情景会话 (ADR-0033): content validation, import script and student API."""
import copy
import json
import os
import uuid

import pytest
import sqlalchemy as sa

from app.dialogue_content import validate_dialogue
from app.dialogue_import import import_dialogues, load_files, main
from test_topic_practice import USER_A, USER_B, auth, make_client  # noqa: F401

requires_db = pytest.mark.skipif(not os.environ.get("DATABASE_URL"),
                                 reason="DATABASE_URL not set")


def sample(dialogue_id="t-office-01", **extra) -> dict:
    return {
        "format": "dialogue-draft-v1", "id": dialogue_id, "category": "职场",
        "keywords": ["朝会"], "title": {"ja": "{朝会|あさかい}", "zh": "早会"},
        "level": "N2-N1", "scene": {"place": "办公室", "topic": "进度确认"},
        "speakers": [{"key": "a", "name": "{佐々木|ささき}", "role": "负责人"}],
        "sections": [{"title": "开始", "turns": [
            {"speaker": "a", "ja": "{巻|ま}き{取|と}ります。", "zh": "我来接手。"}]}],
        "vocabulary": [{"word": "巻き取る", "reading": "まきとる", "zh": "接手"}],
        "grammar": [], "qa": [], "exercises": [], **extra,
    }


@pytest.fixture(autouse=True)
def _wipe(request):
    if not os.environ.get("DATABASE_URL"):
        yield
        return
    engine = request.getfixturevalue("pg_engine")

    def wipe():
        with engine.begin() as c:
            c.execute(sa.text("DELETE FROM dialogues"))
    wipe()
    yield
    wipe()


def test_valid_sample_passes_including_inflected_vocabulary():
    assert validate_dialogue(sample()) == []


@pytest.mark.parametrize("mutate, expected", [
    (lambda d: d.update(id="Bad Id"), "id:"),
    (lambda d: d.update(level="N6"), "level:"),
    (lambda d: d.update(keywords=[]), "keywords:"),
    (lambda d: d["sections"][0]["turns"][0].update(ja="会議です。"), "漏注音"),
    (lambda d: d["sections"][0]["turns"][0].update(ja="{です|です}"), "不含汉字"),
    (lambda d: d["sections"][0]["turns"][0].update(ja="{会|カイ}"), "不是平假名"),
    (lambda d: d["sections"][0]["turns"][0].update(ja="{会|かい"), "标记不完整"),
    (lambda d: d["sections"][0]["turns"][0].update(speaker="x"), "未知说话人"),
    (lambda d: d["sections"][0]["turns"][0].update(zh=""), "turns[1].zh"),
    (lambda d: d["vocabulary"][0].update(word="見積もり"), "没有在对话中出现"),
    (lambda d: d.update(sections=[]), "sections:"),
    (lambda d: d.update(sections="x"), "sections:"),
    (lambda d: d.update(title=None), "title"),
    (lambda d: d.update(grammar=[{"pattern": "p", "meaning": "m", "examples": []}]),
     "examples"),
])
def test_invalid_content_is_reported(mutate, expected):
    data = copy.deepcopy(sample())
    mutate(data)
    assert any(expected in e for e in validate_dialogue(data))


@pytest.mark.parametrize("junk", [None, [], "x", {}, {"speakers": [1], "sections": [None]}])
def test_malformed_input_never_crashes(junk):
    assert validate_dialogue(junk)


def test_load_files_rejects_bad_json_and_duplicate_ids(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(sample()), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(sample()), encoding="utf-8")
    (tmp_path / "c.json").write_text("{", encoding="utf-8")
    items, problems = load_files(sorted(tmp_path.iterdir()))
    assert len(items) == 1 and len(problems) == 2
    # an invalid file aborts before any database access
    assert main([str(tmp_path / "c.json"), "--apply"]) == 1


def test_draft_samples_in_docs_stay_valid():
    from pathlib import Path
    folder = Path(__file__).resolve().parents[2] / "docs" / "dialogue-drafts"
    paths = sorted(folder.glob("dialogue-*.json"))
    items, problems = load_files(paths)
    assert problems == {} and len(items) == len(paths) >= 2


def count(engine) -> int:
    with engine.connect() as c:
        return c.execute(sa.text("SELECT count(*) FROM dialogues")).scalar_one()


@requires_db
def test_dry_run_writes_nothing(pg_engine):
    report = import_dialogues(pg_engine, [sample()], apply=False, publish=True)
    assert report["created"] == ["t-office-01"] and report["applied"] is False
    assert count(pg_engine) == 0


@requires_db
def test_import_is_draft_by_default_then_update_and_publish(pg_engine):
    run = lambda d, **kw: import_dialogues(pg_engine, [d], apply=True,
                                           **{"publish": False, **kw})
    assert run(sample())["created"] == ["t-office-01"]
    assert run(sample())["unchanged"] == ["t-office-01"]
    changed = sample(category="学校")
    assert run(changed)["updated"] == ["t-office-01"]
    assert run(changed, publish=True)["published"] == ["t-office-01"]
    # a later update keeps it published
    assert run(sample())["updated"] == ["t-office-01"]
    with pg_engine.connect() as c:
        row = c.execute(sa.text("SELECT status, category, source FROM dialogues")).one()
    assert tuple(row) == ("published", "职场", "manual")


def add_user(engine, user_id):
    with engine.begin() as c:
        c.execute(sa.text(
            "INSERT INTO users (id, email, display_name, password_hash)"
            " VALUES (:id, :e, 't', 'x')"
            " ON CONFLICT (id) DO NOTHING"),
            {"id": user_id, "e": f"{uuid.UUID(str(user_id)).hex}@example.test"})


@requires_db
def test_database_rejects_unknown_status(pg_engine):
    import_dialogues(pg_engine, [sample()], apply=True, publish=False)
    with pytest.raises(sa.exc.IntegrityError), pg_engine.begin() as c:
        c.execute(sa.text("UPDATE dialogues SET status = 'x'"))


@requires_db
def test_api_requires_authentication(pg_engine, monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    assert client.get("/api/dialogues").status_code == 401
    assert client.get("/api/dialogues/t-office-01").status_code == 401


@requires_db
def test_api_shows_published_only_without_internal_fields(pg_engine, monkeypatch):
    data = sample(internal_note="secret")
    data["sections"][0]["turns"][0]["private"] = "secret"
    import_dialogues(pg_engine, [data], apply=True, publish=True)
    import_dialogues(pg_engine, [sample("t-draft")], apply=True, publish=False)
    import_dialogues(pg_engine, [sample("t-hidden")], apply=True, publish=True)
    with pg_engine.begin() as c:
        c.execute(sa.text("UPDATE dialogues SET status = 'hidden' WHERE id = 't-hidden'"))
    client = make_client(monkeypatch, pg_engine)

    listed = client.get("/api/dialogues", headers=auth(USER_A)).json()["dialogues"]
    assert [d["id"] for d in listed] == ["t-office-01"]
    assert set(listed[0]) == {"id", "category", "level", "title_ja", "title_zh",
                              "keywords", "scene"}

    r = client.get("/api/dialogues/t-office-01", headers=auth(USER_A))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"id", "category", "level", "title_ja", "title_zh",
                         "keywords", "scene", "speakers", "sections",
                         "vocabulary", "grammar", "qa", "exercises"}
    assert "secret" not in r.text

    for hidden in ("t-draft", "t-hidden", "missing"):
        r = client.get(f"/api/dialogues/{hidden}", headers=auth(USER_A))
        assert r.status_code == 404
        assert r.json()["detail"]["code"] == "dialogue_not_found"


@requires_db
def test_user_owned_dialogue_is_private(pg_engine, monkeypatch):
    add_user(pg_engine, USER_A)
    import_dialogues(pg_engine, [sample()], apply=True, publish=True)
    with pg_engine.begin() as c:
        c.execute(sa.text("UPDATE dialogues SET owner_user_id = :u"), {"u": USER_A})
    client = make_client(monkeypatch, pg_engine)
    assert client.get("/api/dialogues/t-office-01", headers=auth(USER_A)).status_code == 200
    assert client.get("/api/dialogues/t-office-01", headers=auth(USER_B)).status_code == 404
    assert client.get("/api/dialogues", headers=auth(USER_B)).json() == {"dialogues": []}
    # the import script never overwrites someone's own content
    with pytest.raises(ValueError):
        import_dialogues(pg_engine, [sample(category="学校")], apply=True, publish=False)
