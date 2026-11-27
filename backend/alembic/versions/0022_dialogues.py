"""情景会话 (ADR-0033): standalone `dialogues` table.

Independent from Canonical/Release and the study domain. `body` holds the
validated content (scene, speakers, sections, study material); source/model
columns are internal provenance and never reach students.
"""
from alembic import op

revision = "0022_dialogues"
down_revision = "0021_question_type_labels_zh"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE dialogues (
            id text PRIMARY KEY,
            category text NOT NULL,
            level text NOT NULL,
            title_ja text NOT NULL,
            title_zh text NOT NULL,
            keywords jsonb NOT NULL,
            body jsonb NOT NULL,
            content_hash text NOT NULL,
            status text NOT NULL DEFAULT 'draft',
            source text NOT NULL DEFAULT 'manual',
            model text,
            prompt_version text,
            owner_user_id uuid REFERENCES users(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_dialogues_id CHECK (id ~ '^[a-z0-9][a-z0-9-]{0,63}$'),
            CONSTRAINT ck_dialogues_status CHECK (status IN ('draft', 'published', 'hidden')),
            CONSTRAINT ck_dialogues_source CHECK (source IN ('manual', 'api'))
        )
    """)
    op.execute("CREATE INDEX ix_dialogues_visible ON dialogues (category, id)"
               " WHERE status = 'published'")


def downgrade() -> None:
    op.execute("DROP TABLE dialogues")
