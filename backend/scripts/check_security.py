"""Check on the real database that organizations cannot see each other.

The test users and organizations are never saved.
"""

from uuid import uuid4

from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError

from app.core.database import get_engine, user_session
from scripts.admin_database import APP_ROLE, get_admin_engine

failures = 0


def check(name: str, passed: bool) -> None:
    global failures
    failures += not passed
    print(f"{'PASS' if passed else 'FAIL'}  {name}")


def check_login() -> None:
    with get_engine().connect() as connection:
        row = connection.execute(
            text(
                "select current_user as name, rolsuper or rolbypassrls as unlimited "
                "from pg_roles where rolname = current_user"
            )
        ).one()
        owned = connection.execute(
            text("select count(*) from pg_tables where tableowner = current_user")
        ).scalar_one()
    check("Backend uses the limited login", row.name == APP_ROLE)
    check("Limited login must obey the data rules", not row.unlimited)
    check("Limited login owns no tables", owned == 0)


def check_connection_reuse() -> None:
    question = text("select app.current_user_id()")
    user = uuid4()
    with user_session(user) as session:
        during = session.execute(question).scalar_one()
    with get_engine().connect() as connection:
        after = connection.execute(question).scalar_one()
    check("User is known during a request", during == user)
    check("User is forgotten after a request", after is None)


def is_blocked(connection: Connection, statement: str, values: dict) -> bool:
    attempt = connection.begin_nested()
    try:
        changed = connection.execute(text(statement), values).rowcount
    except ProgrammingError:
        return True
    finally:
        attempt.rollback()
    return changed == 0


def check_isolation() -> None:
    user_a, user_b = uuid4(), uuid4()
    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            organizations = {}
            for user in (user_a, user_b):
                connection.execute(text("reset role"))
                connection.execute(
                    text("insert into auth.users (id) values (:id)"), {"id": user}
                )
                connection.execute(text(f"set local role {APP_ROLE}"))
                connection.execute(
                    text("select set_config('app.user_id', :id, true)"),
                    {"id": str(user)},
                )
                connection.execute(
                    text(
                        "insert into app.profiles (id, full_name) "
                        "values (:id, 'Security check')"
                    ),
                    {"id": user},
                )
                organizations[user] = connection.execute(
                    text("select app.create_organization('Security check')")
                ).scalar_one()

            # From here on, the connection acts as user B.
            seen = connection.execute(
                text("select id from app.organizations")
            ).scalars().all()
            members = connection.execute(
                text("select user_id from app.organization_members")
            ).scalars().all()
            profiles = connection.execute(
                text("select id from app.profiles")
            ).scalars().all()
            check("B sees only B's organization", seen == [organizations[user_b]])
            check("B sees only B's members", members == [user_b])
            check("B sees only B's profile", profiles == [user_b])

            other = {"org": organizations[user_a], "user": user_b}
            check(
                "B cannot rename A's organization",
                is_blocked(
                    connection,
                    "update app.organizations set name = 'Changed' where id = :org",
                    other,
                ),
            )
            check(
                "B cannot join A's organization",
                is_blocked(
                    connection,
                    "insert into app.organization_members "
                    "(organization_id, user_id, role) values (:org, :user, 'owner')",
                    other,
                ),
            )
        finally:
            transaction.rollback()


def main() -> None:
    check_login()
    check_connection_reuse()
    check_isolation()
    if failures:
        raise SystemExit(f"{failures} check(s) failed. Do not continue.")
    print("All checks passed.")


if __name__ == "__main__":
    main()
