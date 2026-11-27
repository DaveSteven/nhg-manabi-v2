"""会话草稿 JSON 的结构与注音检查。用法：python3 check_dialogue.py dialogue-01.json

规则在 backend/app/dialogue_content.py（与导入脚本共用）。
只检查格式：读音、语法讲解、翻译是否正确，内容是否越界，仍需人工看。
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.dialogue_content import validate_dialogue  # noqa: E402


def main(path: str) -> int:
    with open(path, encoding="utf-8") as file:
        errors = validate_dialogue(json.load(file))
    for error in errors:
        print(error)
    print("通过" if not errors else f"共 {len(errors)} 个问题")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
