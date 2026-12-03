"""Vocabulary question types: converter code mapping and the one-off retype of
already converted packages (docs/audits/2026-12-03-question-type-audit.md)."""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"{name}_vt", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


conv = load_script("canonical_v2")
retype = load_script("retype_vocabulary")


def test_source_codes_map_to_exam_question_types():
    got = {c: (conv.QUESTION_TYPE_IDS[c], conv.QUESTION_TYPE_LABELS[c][1])
           for c in (13, 14, 15, 16)}
    assert got == {
        13: ("vocabulary_word_formation", "词语构成"),
        14: ("vocabulary_context", "语境填空"),
        15: ("vocabulary_paraphrase", "近义替换"),
        16: ("vocabulary_usage", "词语用法"),
    }


def records(types, level="N2"):
    def rid(i):
        return f"JLPTGO-{level}-2000-07-ly-{i:02d}"
    layers = [{"id": rid(i), "section": "vocabulary", "position": i,
               "question_type_id": f"vocabulary_{t}"}
              for i, t in enumerate(types, 1)]
    # one unit per layer carries a stray type, as in a few real exams
    units = [{"id": f"{la['id']}-u01", "layer_id": la["id"],
              "question_type_id": "vocabulary_kanji_reading"} for la in layers]
    questions = [{"id": f"{u['id']}-q01", "unit_id": u["id"],
                  "question_type_id": u["question_type_id"]} for u in units]
    return {"exam.json": [{"level": level}], "layers.jsonl": layers,
            "units.jsonl": units, "questions.jsonl": questions,
            "question_types.jsonl": [
                {"id": f"vocabulary_{t}", "subject": "vocabulary"}
                for t in sorted(set(types))]}


OLD_N2 = ["kanji_reading", "orthography", "context", "paraphrase", "usage",
          "word_formation"]
NEW_N2 = ["kanji_reading", "orthography", "word_formation", "context",
          "paraphrase", "usage"]


def test_retype_aligns_layers_units_and_questions():
    r = records(OLD_N2)
    assert retype.retype(r) is True
    expected = [f"vocabulary_{t}" for t in NEW_N2]
    for name in ("layers.jsonl", "units.jsonl", "questions.jsonl"):
        assert [x["question_type_id"] for x in r[name]] == expected, name
    assert {q["id"] for q in r["question_types.jsonl"]} == set(expected)


def test_retype_leaves_a_correct_package_alone():
    r = records(NEW_N2)
    for name in ("units.jsonl", "questions.jsonl"):
        for x, layer in zip(r[name], r["layers.jsonl"]):
            x["question_type_id"] = layer["question_type_id"]
    assert retype.retype(r) is False


def test_retype_refuses_an_unknown_layout():
    with pytest.raises(ValueError):
        retype.retype(records(["kanji_reading", "usage"]))


def with_stray(layer_type, unit_type, section="reading"):
    return {
        "layers.jsonl": [{"id": "ly", "section": section,
                          "question_type_id": layer_type}],
        "units.jsonl": [{"id": "u", "layer_id": "ly",
                         "question_type_id": unit_type}],
        "questions.jsonl": [{"id": "q", "unit_id": "u",
                             "question_type_id": unit_type}],
        "question_types.jsonl": [{"id": layer_type}, {"id": unit_type}],
    }


@pytest.mark.parametrize("layer, unit, section", [
    ("listening_quick_response", "listening_speech_expression", "listening"),
    ("reading_integrated", "reading_long", "reading"),
    ("reading_integrated", "reading_medium", "reading"),
    ("reading_long", "reading_medium", "reading"),
])
def test_stray_units_take_their_layer_type(layer, unit, section):
    r = with_stray(layer, unit, section)
    assert retype.align_units(r) is True
    assert r["units.jsonl"][0]["question_type_id"] == layer
    assert r["questions.jsonl"][0]["question_type_id"] == layer
    assert [t["id"] for t in r["question_types.jsonl"]] == [layer]
    assert retype.align_units(r) is False


def test_unreviewed_mismatch_is_refused():
    with pytest.raises(ValueError):
        retype.align_units(with_stray("reading_short", "reading_long"))


def test_reading_labels_follow_passage_length():
    labels = {c: conv.QUESTION_TYPE_LABELS[c] for c in (32, 33)}
    assert labels == {32: ("内容理解（中編）", "内容理解（中篇）"),
                      33: ("内容理解（長編）", "内容理解（长篇）")}
