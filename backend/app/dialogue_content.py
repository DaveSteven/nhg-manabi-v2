"""Validation of the `dialogue-draft-v1` content format (ADR-0033).

Pure stdlib so `docs/dialogue-drafts/check_dialogue.py` can run it without
the backend environment. Checks structure and furigana markup only: it does
NOT verify that readings, grammar notes or translations are correct, nor
that the content respects the topic boundaries — those need a human.

Furigana markup: `{漢字|かんじ}`.
"""
import re

FORMAT = "dialogue-draft-v1"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
LEVEL_RE = re.compile(r"^N[1-5](-N[1-5])?$")
RUBY = re.compile(r"\{([^{}|]+)\|([^{}|]+)\}")
KANJI = re.compile(r"[一-鿿々]")
KANA = re.compile(r"^[ぁ-ゖー]+$")
# optional study material: absent/empty lists are fine (the page hides the tab)
MATERIAL_KEYS = ("vocabulary", "grammar", "qa", "exercises")


def plain(text: str) -> str:
    return RUBY.sub(r"\1", text)


def appears(word: str, text: str) -> bool:
    """原形出现，或动词/形容词的活用形出现（去掉词尾假名后匹配）。"""
    if word in text:
        return True
    return len(word) > 2 and word[-1] in "うくぐすつぬぶむるい" and word[:-1] in text


class _Checker:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def text(self, where: str, value: object) -> str:
        """A required non-empty plain string."""
        if not isinstance(value, str) or not value.strip():
            self.errors.append(f"{where}: 缺少文字内容")
            return ""
        return value

    def ja(self, where: str, value: object) -> str:
        """A required Japanese string whose every kanji carries furigana."""
        value = self.text(where, value)
        for base, reading in RUBY.findall(value):
            if not KANJI.search(base):
                self.errors.append(f"{where}: 给不含汉字的内容注音 {{{base}|{reading}}}")
            if not KANA.match(reading):
                self.errors.append(f"{where}: 读音不是平假名 {{{base}|{reading}}}")
        rest = RUBY.sub("", value)
        if re.search(r"[{}|]", rest):
            self.errors.append(f"{where}: 注音标记不完整")
        if missing := KANJI.findall(rest):
            self.errors.append(f"{where}: 漏注音 {''.join(missing)}")
        return value

    def obj(self, where: str, value: object) -> dict:
        if not isinstance(value, dict):
            self.errors.append(f"{where}: 应该是对象")
            return {}
        return value

    def items(self, where: str, value: object, required: bool = True) -> list:
        """(path, object) pairs of a list of objects."""
        if value is None and not required:
            return []
        if not isinstance(value, list) or (required and not value):
            self.errors.append(f"{where}: 应该是{'非空' if required else ''}列表")
            return []
        return [(f"{where}[{i}]", self.obj(f"{where}[{i}]", v))
                for i, v in enumerate(value, 1)]


def validate_dialogue(data: object) -> list[str]:
    """Every problem found, in document order; empty list = acceptable."""
    c = _Checker()
    root = c.obj("根", data)
    if not root:
        return c.errors or ["根: 内容为空"]
    if root.get("format") != FORMAT:
        c.errors.append(f"format: 必须是 {FORMAT}")
    if not ID_RE.match(c.text("id", root.get("id"))):
        c.errors.append("id: 只能用小写字母、数字和连字符，最长 64")
    c.text("category", root.get("category"))
    if not LEVEL_RE.match(c.text("level", root.get("level"))):
        c.errors.append("level: 应为 N1…N5 或区间如 N2-N1")
    keywords = root.get("keywords")
    if (not isinstance(keywords, list) or not keywords
            or not all(isinstance(k, str) and k.strip() for k in keywords)):
        c.errors.append("keywords: 应该是非空字符串列表")
    elif len(set(keywords)) != len(keywords):
        c.errors.append("keywords: 有重复项")
    title = c.obj("title", root.get("title"))
    c.ja("title.ja", title.get("ja"))
    c.text("title.zh", title.get("zh"))
    scene = c.obj("scene", root.get("scene"))
    c.text("scene.place", scene.get("place"))
    c.text("scene.topic", scene.get("topic"))

    speakers: set[str] = set()
    for where, s in c.items("speakers", root.get("speakers")):
        key = c.text(f"{where}.key", s.get("key"))
        if key in speakers:
            c.errors.append(f"{where}.key: 重复 {key}")
        speakers.add(key)
        c.ja(f"{where}.name", s.get("name"))
        c.text(f"{where}.role", s.get("role"))

    dialogue = ""
    for where, section in c.items("sections", root.get("sections")):
        c.text(f"{where}.title", section.get("title"))
        for at, turn in c.items(f"{where}.turns", section.get("turns")):
            if c.text(f"{at}.speaker", turn.get("speaker")) not in speakers:
                c.errors.append(f"{at}.speaker: 未知说话人 {turn.get('speaker')}")
            dialogue += plain(c.ja(f"{at}.ja", turn.get("ja")))
            c.text(f"{at}.zh", turn.get("zh"))

    for where, w in c.items("vocabulary", root.get("vocabulary"), required=False):
        word = c.text(f"{where}.word", w.get("word"))
        c.text(f"{where}.reading", w.get("reading"))
        c.text(f"{where}.zh", w.get("zh"))
        if word and not appears(word, dialogue):
            c.errors.append(f"{where}: 「{word}」没有在对话中出现")
    for where, g in c.items("grammar", root.get("grammar"), required=False):
        c.text(f"{where}.pattern", g.get("pattern"))
        c.text(f"{where}.meaning", g.get("meaning"))
        for at, ex in c.items(f"{where}.examples", g.get("examples")):
            c.ja(f"{at}.ja", ex.get("ja"))
            c.text(f"{at}.zh", ex.get("zh"))
    for where, q in c.items("qa", root.get("qa"), required=False):
        c.text(f"{where}.label", q.get("label"))
        c.ja(f"{where}.question", q.get("question"))
        c.ja(f"{where}.answer", q.get("answer"))
    for where, e in c.items("exercises", root.get("exercises"), required=False):
        c.text(f"{where}.zh", e.get("zh"))
        c.ja(f"{where}.answer", e.get("answer"))
    return c.errors


def build_body(data: dict) -> dict:
    """The stored/served body: a whitelist of fields, so unknown keys in an
    imported file never reach students. Call only on validated data."""
    def pick(obj: dict, *keys: str) -> dict:
        return {k: obj[k] for k in keys}

    return {
        "scene": pick(data["scene"], "place", "topic"),
        "speakers": [pick(s, "key", "name", "role") for s in data["speakers"]],
        "sections": [{"title": s["title"],
                      "turns": [pick(t, "speaker", "ja", "zh") for t in s["turns"]]}
                     for s in data["sections"]],
        "vocabulary": [pick(w, "word", "reading", "zh")
                       for w in data.get("vocabulary") or []],
        "grammar": [{"pattern": g["pattern"], "meaning": g["meaning"],
                     "examples": [pick(x, "ja", "zh") for x in g["examples"]]}
                    for g in data.get("grammar") or []],
        "qa": [pick(q, "label", "question", "answer") for q in data.get("qa") or []],
        "exercises": [pick(e, "zh", "answer") for e in data.get("exercises") or []],
    }
