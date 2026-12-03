"""Images attached to a question (not to the unit's materials) are listed in
the public unit payload, so the client can render them."""
import copy
import os
import tempfile
from pathlib import Path

import pytest

from conftest import CLOZE_UNIT, PACKAGE_ID, SINGLE_UNIT
from importer_fixture import make_provenance, make_records, write_zip
from test_study_flow import Q1, Q3, make_client

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="DATABASE_URL not set; requires migrated PostgreSQL")

IMAGE = "JLPTGO-N5-TEST-EX-as009"


def publish_with_question_image(pg_engine) -> str:
    from app.importer.reader import load_archive
    from app.importer.staging import stage_package
    from app.publisher import auto_publish_package

    records = copy.deepcopy(make_records())
    records["assets.jsonl"].append({
        **records["assets.jsonl"][0], "id": IMAGE,
        "storage_key": "assets/test/q.png", "mime_type": "image/png",
        "sha256": "c" * 64, "duration_ms": None})
    next(q for q in records["questions.jsonl"]
         if q["id"] == Q3)["media_asset_ids"] = [IMAGE]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "img.zip")
        write_zip(records, make_provenance(), path)
        stage_package(pg_engine, load_archive(Path(path))[0])
    return auto_publish_package(pg_engine, PACKAGE_ID)["release_id"]


@requires_db
def test_question_images_are_listed(pg_engine, clean_publish, monkeypatch):
    client = make_client(monkeypatch, pg_engine)
    release = publish_with_question_image(pg_engine)

    def questions(unit):
        r = client.get(f"/api/releases/{release}/units/{unit}")
        assert r.status_code == 200, r.text
        return {q["id"]: q for q in r.json()["questions"]}

    assert questions(SINGLE_UNIT)[Q3]["image_asset_ids"] == [IMAGE]
    # absent, not empty, so clients without the field keep working elsewhere
    assert "image_asset_ids" not in questions(CLOZE_UNIT)[Q1]
