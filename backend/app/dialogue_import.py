"""Import hand-prepared 情景会话 files into `dialogues` (ADR-0033).

  python -m app.dialogue_import FILE.json [FILE.json ...] [--apply] [--publish]

Default is a dry run: the whole import happens in one transaction that is
rolled back. `--apply` commits. Any invalid file (or duplicate id between the
files) aborts the whole batch. New rows are `draft` (invisible to students)
unless `--publish`; updating keeps the current status unless `--publish`.
Content is overwritten in place — there is no versioning. Passing validation
does not mean readings, translations or topics were reviewed.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.dialogue_content import build_body, validate_dialogue


def load_files(paths: list[Path]) -> tuple[list[dict], dict[str, list[str]]]:
    """(valid contents, {path: problems})."""
    items, problems, seen = [], {}, set()
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            problems[str(path)] = [f"无法读取 JSON：{exc}"]
            continue
        errors = validate_dialogue(data)
        if not errors and data["id"] in seen:
            errors = [f"id: 本批次内重复 {data['id']}"]
        if errors:
            problems[str(path)] = errors
        else:
            seen.add(data["id"])
            items.append(data)
    return items, problems


def _row(data: dict) -> dict:
    row = {"id": data["id"], "category": data["category"].strip(),
           "level": data["level"], "title_ja": data["title"]["ja"],
           "title_zh": data["title"]["zh"], "keywords": data["keywords"],
           "body": build_body(data)}
    canonical = json.dumps(row, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    row["content_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    row["keywords"] = json.dumps(row["keywords"], ensure_ascii=False)
    row["body"] = json.dumps(row["body"], ensure_ascii=False)
    return row


def import_dialogues(engine: Engine, items: list[dict], *, apply: bool,
                     publish: bool) -> dict:
    report = {"created": [], "updated": [], "unchanged": [], "published": [],
              "applied": apply}
    with engine.connect() as conn:
        tx = conn.begin()
        for data in items:
            row = _row(data)
            current = conn.execute(text(
                "SELECT content_hash, status, owner_user_id FROM dialogues"
                " WHERE id = :id FOR UPDATE"), row).mappings().first()
            if current is None:
                conn.execute(text(
                    "INSERT INTO dialogues (id, category, level, title_ja, title_zh,"
                    " keywords, body, content_hash, status)"
                    " VALUES (:id, :category, :level, :title_ja, :title_zh,"
                    " CAST(:keywords AS jsonb), CAST(:body AS jsonb), :content_hash,"
                    " :status)"),
                    {**row, "status": "published" if publish else "draft"})
                report["created"].append(row["id"])
                if publish:
                    report["published"].append(row["id"])
                continue
            if current["owner_user_id"] is not None:
                tx.rollback()
                raise ValueError(f"{row['id']} 属于某个用户，不能用导入脚本覆盖")
            if current["content_hash"] == row["content_hash"]:
                report["unchanged"].append(row["id"])
            else:
                conn.execute(text(
                    "UPDATE dialogues SET category = :category, level = :level,"
                    " title_ja = :title_ja, title_zh = :title_zh,"
                    " keywords = CAST(:keywords AS jsonb), body = CAST(:body AS jsonb),"
                    " content_hash = :content_hash, updated_at = now()"
                    " WHERE id = :id"), row)
                report["updated"].append(row["id"])
            if publish and current["status"] != "published":
                conn.execute(text(
                    "UPDATE dialogues SET status = 'published', updated_at = now()"
                    " WHERE id = :id"), row)
                report["published"].append(row["id"])
        if apply:
            tx.commit()
        else:
            tx.rollback()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--apply", action="store_true", help="commit (default: dry run)")
    parser.add_argument("--publish", action="store_true",
                        help="make the imported dialogues visible to students")
    args = parser.parse_args(argv)
    items, problems = load_files(args.files)
    if problems:
        print(json.dumps({"invalid": problems}, ensure_ascii=False, indent=2))
        return 1
    from app.db.engine import get_engine
    report = import_dialogues(get_engine(), items, apply=args.apply,
                              publish=args.publish)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
