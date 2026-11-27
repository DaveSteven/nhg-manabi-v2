"""会话草稿 JSON 的结构与注音检查。用法：python3 check_dialogue.py dialogue-01.json

只检查格式：读音是否正确、语法讲解是否正确、是否含真实人名/案件号，仍需人工看。
"""

import json
import re
import sys

RUBY = re.compile(r"\{([^{}|]+)\|([^{}|]+)\}")
KANJI = re.compile(r"[一-鿿々]")
KANA = re.compile(r"^[ぁ-ゖー]+$")

errors: list[str] = []


def plain(text: str) -> str:
    return RUBY.sub(r"\1", text)


def check_ja(where: str, text: object) -> None:
    if not isinstance(text, str) or not text:
        errors.append(f"{where}: 缺少日语内容")
        return
    for base, reading in RUBY.findall(text):
        if not KANJI.search(base):
            errors.append(f"{where}: 给不含汉字的内容注音 {{{base}|{reading}}}")
        if not KANA.match(reading):
            errors.append(f"{where}: 读音不是平假名 {{{base}|{reading}}}")
    rest = RUBY.sub("", text)
    if re.search(r"[{}|]", rest):
        errors.append(f"{where}: 注音标记不完整")
    if missing := KANJI.findall(rest):
        errors.append(f"{where}: 漏注音 {''.join(missing)}")


def appears(word: str, text: str) -> bool:
    """原形出现，或动词/形容词的活用形出现（去掉词尾假名后匹配）。"""
    if word in text:
        return True
    return len(word) > 2 and word[-1] in "うくぐすつぬぶむるい" and word[:-1] in text


def need(where: str, obj: dict, *keys: str) -> None:
    for key in keys:
        if not obj.get(key):
            errors.append(f"{where}: 缺少字段 {key}")


def main(path: str) -> int:
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    need("根", data, "format", "id", "category", "keywords", "title", "level", "scene",
         "speakers", "sections", "vocabulary", "grammar", "qa", "exercises")
    check_ja("title", data.get("title", {}).get("ja"))
    speakers = set()
    for speaker in data.get("speakers", []):
        need("speakers", speaker, "key", "name", "role")
        speakers.add(speaker.get("key"))
        check_ja("speakers.name", speaker.get("name"))
    dialogue = ""
    for i, section in enumerate(data.get("sections", []), 1):
        need(f"sections[{i}]", section, "title", "turns")
        for j, turn in enumerate(section.get("turns", []), 1):
            where = f"sections[{i}].turns[{j}]"
            need(where, turn, "speaker", "ja", "zh")
            if turn.get("speaker") not in speakers:
                errors.append(f"{where}: 未知说话人 {turn.get('speaker')}")
            check_ja(where, turn.get("ja"))
            dialogue += plain(turn.get("ja") or "")
    for i, word in enumerate(data.get("vocabulary", []), 1):
        need(f"vocabulary[{i}]", word, "word", "reading", "zh")
        if word.get("word") and not appears(word["word"], dialogue):
            errors.append(f"vocabulary[{i}]: 「{word['word']}」没有在对话中出现")
    for i, grammar in enumerate(data.get("grammar", []), 1):
        need(f"grammar[{i}]", grammar, "pattern", "meaning", "examples")
        for j, example in enumerate(grammar.get("examples", []), 1):
            need(f"grammar[{i}].examples[{j}]", example, "ja", "zh")
            check_ja(f"grammar[{i}].examples[{j}]", example.get("ja"))
    for i, item in enumerate(data.get("qa", []), 1):
        need(f"qa[{i}]", item, "label", "question", "answer")
        check_ja(f"qa[{i}].question", item.get("question"))
        check_ja(f"qa[{i}].answer", item.get("answer"))
    for i, item in enumerate(data.get("exercises", []), 1):
        need(f"exercises[{i}]", item, "zh", "answer")
        check_ja(f"exercises[{i}].answer", item.get("answer"))

    for error in errors:
        print(error)
    print("通过" if not errors else f"共 {len(errors)} 个问题")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
