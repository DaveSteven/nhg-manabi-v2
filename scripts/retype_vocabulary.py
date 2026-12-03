#!/usr/bin/env python3
"""One-off: fix question types in already converted packages.

The converter used to map source codes 13-16 one step off. This rewrites the
vocabulary types by level and 問題 number, and gives stray reading/listening
units their 問題's type, into NEW package directories; sources are never
touched. Content (prompts, options, keys, explanations) is copied verbatim.

    PYTHONPATH=backend python scripts/retype_vocabulary.py SRC_DIR DST_DIR
"""
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

# vocabulary 問題1.. per level
LAYOUT = {
    "N1": ["kanji_reading", "context", "paraphrase", "usage"],
    "N2": ["kanji_reading", "orthography", "word_formation", "context",
           "paraphrase", "usage"],
    "N3": ["kanji_reading", "orthography", "context", "paraphrase", "usage"],
    "N4": ["kanji_reading", "orthography", "context", "paraphrase", "usage"],
    "N5": ["kanji_reading", "orthography", "context", "paraphrase"],
}
# the only wrong layouts this script is allowed to rewrite
SHIFTED = {
    "N1": ["kanji_reading", "paraphrase", "usage", "word_formation"],
    "N2": ["kanji_reading", "orthography", "context", "paraphrase", "usage",
           "word_formation"],
    "N3": ["kanji_reading", "orthography", "paraphrase", "usage",
           "word_formation"],
    "N4": ["kanji_reading", "orthography", "paraphrase", "usage",
           "word_formation"],
    "N5": ["kanji_reading", "orthography", "paraphrase", "usage"],
}


# reviewed (unit type -> 問題 type) strays outside vocabulary
STRAYS = {
    ("listening_speech_expression", "listening_quick_response"),
    ("reading_long", "reading_integrated"),
    ("reading_medium", "reading_integrated"),
    ("reading_medium", "reading_long"),
}


def align_units(records: dict[str, list[dict]]) -> bool:
    """Reading/listening units and questions take their layer's type."""
    layer_type = {x["id"]: x["question_type_id"] for x in records["layers.jsonl"]
                  if x["section"] in ("reading", "listening")}
    unit_type = {u["id"]: layer_type[u["layer_id"]]
                 for u in records["units.jsonl"] if u["layer_id"] in layer_type}
    changed = False
    for name, key in (("units.jsonl", "id"), ("questions.jsonl", "unit_id")):
        for item in records[name]:
            new = unit_type.get(item[key])
            old = item["question_type_id"]
            if new and old != new:
                if (old, new) not in STRAYS:
                    raise ValueError(f"unreviewed mismatch {item['id']}: {old} in {new}")
                item["question_type_id"] = new
                changed = True
    if changed:
        used = {x["question_type_id"] for name in
                ("layers.jsonl", "units.jsonl", "questions.jsonl")
                for x in records[name]}
        records["question_types.jsonl"] = [
            t for t in records["question_types.jsonl"] if t["id"] in used]
    return changed


def _converter():
    path = Path(__file__).with_name("canonical_v2.py")
    spec = importlib.util.spec_from_file_location("canonical_v2_retype", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def retype(records: dict[str, list[dict]]) -> bool:
    """Rewrite types in place; False when nothing needs to change."""
    level = records["exam.json"][0]["level"]
    layers = sorted((x for x in records["layers.jsonl"]
                     if x["section"] == "vocabulary"), key=lambda x: x["position"])
    current = [x["question_type_id"].removeprefix("vocabulary_") for x in layers]
    if current not in (LAYOUT[level], SHIFTED[level]):
        raise ValueError(f"unexpected vocabulary layout for {level}: {current}")

    target = {x["id"]: f"vocabulary_{t}" for x, t in zip(layers, LAYOUT[level])}
    unit_target = {u["id"]: target[u["layer_id"]]
                   for u in records["units.jsonl"] if u["layer_id"] in target}
    changed = False
    for name, key, table in (("layers.jsonl", "id", target),
                             ("units.jsonl", "id", unit_target),
                             ("questions.jsonl", "unit_id", unit_target)):
        for item in records[name]:
            new = table.get(item[key])
            if new and item["question_type_id"] != new:
                item["question_type_id"] = new
                changed = True
    if not changed:
        return False

    conv = _converter()
    used = {x["question_type_id"] for name in
            ("layers.jsonl", "units.jsonl", "questions.jsonl")
            for x in records[name]}
    types = {t["id"]: t for t in records["question_types.jsonl"] if t["id"] in used}
    for code, type_id in conv.QUESTION_TYPE_IDS.items():
        if type_id in used and type_id.startswith("vocabulary_"):
            label_ja, label_zh = conv.QUESTION_TYPE_LABELS[code]
            types[type_id] = {
                "record_type": "question_type",
                "schema_version": conv.SCHEMA_VERSION, "id": type_id,
                "source_type_code": code, "subject": "vocabulary",
                "label_zh": label_zh, "label_ja": label_ja,
                "answer_mode": "single_choice", "default_unit_kind": "single",
                "_provisional": False,
            }
    records["question_types.jsonl"] = sorted(
        types.values(), key=lambda t: (t.get("source_type_code", 0), t["id"]))
    return True


def _read(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return [json.loads(text)]
    return [json.loads(line) for line in text.split("\n") if line.strip()]


def rewrite_package(src: Path, dst: Path) -> bool:
    names = ("exam.json", "layers.jsonl", "units.jsonl", "questions.jsonl",
             "question_types.jsonl")
    records = {n: _read(src / n) for n in names}
    changed = [retype(records), align_units(records)]  # run both
    if not any(changed):
        return False
    shutil.copytree(src, dst)
    for name in names[1:]:
        (dst / name).write_text("".join(
            json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n"
            for x in records[name]), encoding="utf-8")
    manifest = json.loads((dst / "manifest.json").read_text(encoding="utf-8"))
    manifest["package_id"] = dst.name
    for item in manifest["files"]:
        raw = (dst / item["path"]).read_bytes()
        item["sha256"], item["bytes"] = hashlib.sha256(raw).hexdigest(), len(raw)
    (dst / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    print(rewrite_package(Path(sys.argv[1]), Path(sys.argv[2])))
