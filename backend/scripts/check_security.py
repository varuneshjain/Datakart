"""Check on the real database that organizations cannot see each other.

The test users and organizations are never saved.
"""

from uuid import uuid4

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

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


def check_every_table_is_protected() -> None:
    with get_engine().connect() as connection:
        unprotected = connection.execute(
            text(
                "select c.relname from pg_class as c "
                "join pg_namespace as n on n.oid = c.relnamespace "
                "where n.nspname = 'app' and c.relkind = 'r' "
                "and not c.relrowsecurity order by 1"
            )
        ).scalars().all()
    check(
        "Every table has row-level security"
        + (f" (missing: {', '.join(unprotected)})" if unprotected else ""),
        not unprotected,
    )


def act_as(connection: Connection, user: object) -> None:
    connection.execute(
        text("select set_config('app.user_id', :id, true)"), {"id": str(user)}
    )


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
    except DBAPIError:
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
                    text("insert into auth.users (id, email) values (:id, :email)"),
                    {"id": user, "email": f"{user}@check.invalid"},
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

            # User A adds a product to A's organization.
            act_as(connection, user_a)
            product_a = connection.execute(
                text(
                    "with category as ("
                    "  insert into app.categories (organization_id, name)"
                    "  values (:org, 'Security check') returning id)"
                    " insert into app.products"
                    " (organization_id, category_id, style_code, name, data_source)"
                    " select :org, id, 'CHECK-1', 'Security check', 'synthetic'"
                    " from category returning id"
                ),
                {"org": organizations[user_a]},
            ).scalar_one()

            check(
                "A can see A's own product",
                connection.execute(text("select count(*) from app.products")).scalar_one() == 1,
            )

            # User A records a decision about a recommendation.
            decision = (
                "insert into app.recommendation_decisions (organization_id, recommendation_key, kind, "
                "title, decision, decided_by) values (:org, 'restock:CHECK-1', 'restock', "
                "'Security check', 'accepted', :user)"
            )
            connection.execute(text(decision), {"org": organizations[user_a], "user": user_a})
            check(
                "A cannot record a decision in someone else's name",
                is_blocked(connection, decision, {"org": organizations[user_a], "user": user_b}),
            )
            check(
                "Decisions cannot be changed",
                is_blocked(connection, "update app.recommendation_decisions set decision = 'dismissed'", {}),
            )
            check(
                "Decisions cannot be deleted",
                is_blocked(connection, "delete from app.recommendation_decisions", {}),
            )

            # With no signed-in user, nothing is visible.
            connection.execute(text("select set_config('app.user_id', '', true)"))
            check(
                "Without a signed-in user, no business data is visible",
                connection.execute(text(
                    "select (select count(*) from app.products) + (select count(*) from app.orders)"
                    " + (select count(*) from app.order_items)"
                )).scalar_one() == 0,
            )

            # From here on, the connection acts as user B.
            act_as(connection, user_b)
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
            check(
                "B cannot see A's products",
                connection.execute(text("select count(*) from app.products")).scalar_one()
                == 0,
            )
            check(
                "B cannot see A's orders or sales",
                connection.execute(text(
                    "select (select count(*) from app.orders where organization_id = :org)"
                    " + (select count(*) from app.order_items where organization_id = :org)"
                    " + (select count(*) from app.returns where organization_id = :org)"
                ), other).scalar_one() == 0,
            )
            check(
                "B cannot see A's decisions",
                connection.execute(text("select count(*) from app.recommendation_decisions")).scalar_one() == 0,
            )
            check(
                "B cannot record a decision for A's organization",
                is_blocked(connection, decision, {"org": organizations[user_a], "user": user_b}),
            )
            check(
                "B cannot add a product to A's organization",
                is_blocked(
                    connection,
                    "insert into app.categories (organization_id, name) "
                    "values (:org, 'Changed')",
                    other,
                ),
            )
            check(
                "B cannot attach a size to A's product",
                is_blocked(
                    connection,
                    "insert into app.product_variants (organization_id, product_id, "
                    "sku, size, colour, mrp, data_source) values ((select id from "
                    "app.organizations limit 1), :product, 'X', 'M', 'Blue', 1, "
                    "'synthetic')",
                    {"product": product_a},
                ),
            )

            # Last, B joins A's organization as a viewer: B may read but not decide.
            connection.execute(text("reset role"))
            connection.execute(
                text("insert into app.organization_members (organization_id, user_id, role) "
                     "values (:org, :user, 'viewer')"),
                other,
            )
            connection.execute(text(f"set local role {APP_ROLE}"))
            act_as(connection, user_b)
            check(
                "A viewer can see the organization's decisions",
                connection.execute(text("select count(*) from app.recommendation_decisions")).scalar_one() == 1,
            )
            check(
                "A viewer cannot record a decision",
                is_blocked(connection, decision, {"org": organizations[user_a], "user": user_b}),
            )
        finally:
            transaction.rollback()


def check_members() -> None:
    """Who may add, change and remove members (migration 0006)."""
    owner, admin, analyst, outsider = (uuid4() for _ in range(4))
    emails = {user: f"{user}@check.invalid" for user in (owner, admin, analyst, outsider)}
    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            for user, email in emails.items():
                connection.execute(text("insert into auth.users (id, email) values (:id, :email)"),
                                   {"id": user, "email": email})
                connection.execute(text("insert into app.profiles (id, full_name) values (:id, 'Members check')"),
                                   {"id": user})
            connection.execute(text(f"set local role {APP_ROLE}"))
            act_as(connection, owner)
            org = connection.execute(text("select app.create_organization('Members check')")).scalar_one()

            def call(statement: str, **values) -> bool:
                """True if the call was refused."""
                return is_blocked(connection, f"select {statement}", {"org": org, **values})

            add = "app.add_member(:org, :email, :role)"
            check("The owner can add an admin",
                  not call(add, email=emails[admin], role="admin")
                  and connection.execute(text(f"select {add}"),
                                         {"org": org, "email": emails[admin], "role": "admin"}).scalar_one() == admin)
            connection.execute(text(f"select {add}"), {"org": org, "email": emails[analyst], "role": "analyst"})
            check("Adding an email with no account is refused",
                  call(add, email="nobody@check.invalid", role="viewer"))
            check("Members cannot be added directly",
                  is_blocked(connection, "insert into app.organization_members (organization_id, user_id, role) "
                                         "values (:org, :user, 'owner')", {"org": org, "user": outsider}))

            act_as(connection, admin)
            check("An admin cannot give the admin role", call(add, email=emails[outsider], role="admin"))
            check("An admin cannot change the owner's role",
                  call("app.change_member_role(:org, :user, 'viewer')", user=owner))
            check("An admin can make an analyst a viewer",
                  not call("app.change_member_role(:org, :user, 'viewer')", user=analyst))
            connection.execute(text("select app.change_member_role(:org, :user, 'viewer')"),
                               {"org": org, "user": analyst})

            act_as(connection, analyst)
            check("A viewer cannot add members", call(add, email=emails[outsider], role="viewer"))
            check("A viewer cannot remove others", call("app.remove_member(:org, :user)", user=admin))

            act_as(connection, outsider)
            check("An outsider cannot list members", call("* from app.organization_member_list(:org)"))
            check("An outsider cannot add themselves", call(add, email=emails[outsider], role="owner"))

            act_as(connection, owner)
            check("The last owner cannot step down",
                  call("app.change_member_role(:org, :user, 'admin')", user=owner))
            check("The last owner cannot leave", call("app.remove_member(:org, :user)", user=owner))
            check("Members list shows emails to members",
                  connection.execute(text("select count(email) from app.organization_member_list(:org)"),
                                     {"org": org}).scalar_one() == 3)

            act_as(connection, analyst)
            check("A member can leave", not call("app.remove_member(:org, :user)", user=analyst))
        finally:
            transaction.rollback()


def check_stock_settings() -> None:
    """Who may read and save stock settings (migration 0007)."""
    owner, analyst, outsider = (uuid4() for _ in range(3))
    with get_admin_engine().connect() as connection:
        transaction = connection.begin()
        try:
            for user in (owner, analyst, outsider):
                connection.execute(text("insert into auth.users (id, email) values (:id, :email)"),
                                   {"id": user, "email": f"{user}@check.invalid"})
                connection.execute(text("insert into app.profiles (id, full_name) values (:id, 'Stock check')"),
                                   {"id": user})
            connection.execute(text(f"set local role {APP_ROLE}"))
            act_as(connection, owner)
            org = connection.execute(text("select app.create_organization('Stock check')")).scalar_one()
            connection.execute(text("select app.add_member(:org, :email, 'analyst')"),
                               {"org": org, "email": f"{analyst}@check.invalid"})

            save = ("insert into app.stock_settings (organization_id, lead_time_days, lead_time_sd_days, "
                    "service_level, overstock_days, updated_by) values (:org, 20, 5, 95, 90, :user)")
            change = "update app.stock_settings set lead_time_days = 30 where organization_id = :org"
            check("The owner can save stock settings", not is_blocked(connection, save, {"org": org, "user": owner}))
            connection.execute(text(save), {"org": org, "user": owner})
            check("Stock settings outside the limits are refused",
                  is_blocked(connection, "update app.stock_settings set service_level = 100 "
                                         "where organization_id = :org", {"org": org}))

            act_as(connection, analyst)
            check("An analyst can read stock settings",
                  connection.execute(text("select count(*) from app.stock_settings")).scalar_one() == 1)
            check("An analyst cannot change stock settings", is_blocked(connection, change, {"org": org}))

            act_as(connection, outsider)
            check("An outsider cannot see stock settings",
                  connection.execute(text("select count(*) from app.stock_settings")).scalar_one() == 0)
            check("An outsider cannot change stock settings", is_blocked(connection, change, {"org": org}))
            check("An outsider cannot save stock settings",
                  is_blocked(connection, save, {"org": org, "user": outsider}))
        finally:
            transaction.rollback()


def main() -> None:
    check_login()
    check_every_table_is_protected()
    check_connection_reuse()
    check_isolation()
    check_members()
    check_stock_settings()
    if failures:
        raise SystemExit(f"{failures} check(s) failed. Do not continue.")
    print("All checks passed.")


if __name__ == "__main__":
    main()
