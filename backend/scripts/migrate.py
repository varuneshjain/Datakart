"""Apply new SQL files from database/migrations, in order, once each."""

import hashlib
from pathlib import Path

from scripts.admin_database import get_admin_engine

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "database" / "migrations"

CREATE_HISTORY = """
create schema if not exists migrations;
create table if not exists migrations.applied (
    name text primary key,
    checksum text not null,
    applied_at timestamptz not null default now()
);
"""


def main() -> None:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        raise SystemExit(f"No migration files found in {MIGRATIONS_DIR}")

    connection = get_admin_engine().raw_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(CREATE_HISTORY)
            cursor.execute("select name, checksum from migrations.applied")
            applied = dict(cursor.fetchall())
        connection.commit()

        new_count = 0
        for file in files:
            sql = file.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()

            if file.name in applied:
                if applied[file.name] != checksum:
                    raise SystemExit(
                        f"{file.name} was changed after it was applied. "
                        "Undo the change and add a new file instead."
                    )
                continue

            # The file and its history row are saved together or not at all.
            with connection.cursor() as cursor:
                cursor.execute(sql)
                cursor.execute(
                    "insert into migrations.applied (name, checksum) values (%s, %s)",
                    (file.name, checksum),
                )
            connection.commit()
            new_count += 1
            print(f"Applied {file.name}")

        print(f"Done. {new_count} new, {len(files)} total.")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
