"""Prepare the database behind a Playwright run (called by e2e_web_api.sh).

`e2e`    drops and recreates `<DB>_pw`, migrates it, seeds the synthetic N2
         exam (e2e_seed_n2.py), the two dialogue drafts and the test students.
`review` drops `<DB>_review` and refills it from the development database
         (read-only pg_dump inside the local container), then adds a student.

Only databases ending in `_pw` / `_review` are ever dropped. Prints the target
database URL on stdout; everything else goes to stderr.
"""
import contextlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

CONTAINER = os.environ.get("E2E_DB_CONTAINER", "nhg-manabi-v2-db")
PASSWORD = "e2e-local-password"  # local throwaway accounts only
# One student per Playwright project: practice slots are per user.
STUDENTS = {
    "e2e": ["chromium-desktop", "webkit-desktop", "chromium-mobile",
            "webkit-mobile"],
    "review": ["review"],
}


def recreate(base, name: str) -> None:
    assert name.endswith(("_pw", "_review")), name
    admin = create_engine(base.set(database="postgres"),
                          isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()


def clone(source: str, target: str) -> None:
    script = ('set -o pipefail; pg_dump -U "$POSTGRES_USER" --no-owner "$1"'
              ' | psql -q -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 -d "$2"'
              ' >/dev/null')
    subprocess.run(["docker", "exec", CONTAINER, "sh", "-c", script, "sh",
                    source, target], check=True, stdout=sys.stderr)


def add_students(engine, names) -> None:
    from app.student_auth import register, verify_email
    for name in names:
        verify_email(engine, register(engine, f"{name}@e2e.example.com",
                                      PASSWORD, name))


def main() -> None:
    mode = sys.argv[1]
    base = make_url(os.environ["DATABASE_URL"])
    suffix = {"e2e": "_pw", "review": "_review"}[mode]
    name = base.database + suffix
    url = base.set(database=name).render_as_string(hide_password=False)
    with contextlib.redirect_stdout(sys.stderr):
        recreate(base, name)
        if mode == "e2e":
            subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "e2e_seed_n2.py")],
                env={**os.environ, "E2E_DB_SUFFIX": suffix}, check=True,
                stdout=sys.stderr)
        else:
            clone(base.database, name)
        engine = create_engine(url)
        if mode == "e2e":
            from app.dialogue_import import import_dialogues, load_files
            items, problems = load_files(sorted(
                (ROOT / "docs" / "dialogue-drafts").glob("dialogue-*.json")))
            assert not problems, problems
            import_dialogues(engine, items, apply=True, publish=True)
        add_students(engine, STUDENTS[mode])
        engine.dispose()
    print(url)


if __name__ == "__main__":
    main()
