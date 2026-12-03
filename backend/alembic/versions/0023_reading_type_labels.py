"""Name two reading types by the passage length they carry (2026-12-03).

reading_short_set is the exam's 中篇 problem and reading_medium its 長篇 problem
(N1/N3). Display text only: ids, Canonical content and release hashes are
unchanged; publishing never overwrites existing question_types rows.
"""
from alembic import op

revision = "0023_reading_type_labels"
down_revision = "0022_dialogues"
branch_labels = None
depends_on = None

# id: (old zh, old ja), (new zh, new ja)
RENAMES = {
    "reading_short_set": (("内容理解（短篇·多篇）", "内容理解（短編・複数）"),
                          ("内容理解（中篇）", "内容理解（中編）")),
    "reading_medium": (("内容理解（中篇）", "内容理解（中編）"),
                       ("内容理解（长篇）", "内容理解（長編）")),
}


def _apply(source: int, target: int) -> None:
    for type_id, names in RENAMES.items():
        (old_zh, old_ja), (new_zh, new_ja) = names[source], names[target]
        op.execute(
            f"UPDATE question_types SET label_zh = '{new_zh}', label_ja = '{new_ja}'"
            f" WHERE id = '{type_id}' AND label_zh = '{old_zh}' AND label_ja = '{old_ja}'")


def upgrade() -> None:
    _apply(0, 1)


def downgrade() -> None:
    _apply(1, 0)
