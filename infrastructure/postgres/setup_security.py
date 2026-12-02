
import argparse
import secrets

from getpass import getpass
from pathlib import Path
from uuid import uuid4

import psycopg

from psycopg import sql
from psycopg.conninfo import (
    conninfo_to_dict,
    make_conninfo
)

from dotenv import dotenv_values, set_key
from argon2 import PasswordHasher


ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"

ROLE = "opspilot_auth"

ROLES = {"admin", "analyst", "viewer"}


def admin_connection():

    url = dotenv_values(ENV_FILE).get(
        "ADMIN_DATABASE_URL"
    )

    if not url:
        raise RuntimeError("Admin database URL missing")

    return psycopg.connect(
        url,
        connect_timeout=10
    )


def setup():

    config = dotenv_values(ENV_FILE)

    if config.get("AUTH_DATABASE_URL"):
        raise RuntimeError(
            "Auth database already configured"
        )

    admin_url = config.get("ADMIN_DATABASE_URL")

    if not admin_url:
        raise RuntimeError("Admin database URL missing")

    password = secrets.token_urlsafe(32)

    with admin_connection() as conn:

        conn.execute(
            sql.SQL("""
                CREATE ROLE {}
                WITH LOGIN PASSWORD {}
                NOSUPERUSER
                NOCREATEDB
                NOCREATEROLE
                NOREPLICATION
                NOINHERIT
            """).format(
                sql.Identifier(ROLE),
                sql.Literal(password)
            )
        )

        conn.execute("""
            CREATE SCHEMA opspilot_security
        """)

        conn.execute("""
            CREATE TABLE opspilot_security.users (

                user_id TEXT PRIMARY KEY,

                email TEXT UNIQUE NOT NULL,

                password_hash TEXT NOT NULL,

                active BOOLEAN NOT NULL DEFAULT TRUE,

                created_at TIMESTAMPTZ
                    NOT NULL DEFAULT NOW()
            )
        """)

        conn.execute("""
            CREATE TABLE opspilot_security.memberships (

                organization_id TEXT NOT NULL,

                user_id TEXT NOT NULL REFERENCES
                    opspilot_security.users(user_id),

                role TEXT NOT NULL CHECK (
                    role IN ('admin', 'analyst', 'viewer')
                ),

                active BOOLEAN NOT NULL DEFAULT TRUE,

                PRIMARY KEY (organization_id, user_id)
            )
        """)

        conn.execute("""
            CREATE TABLE opspilot_security.resources (

                resource_type TEXT NOT NULL CHECK (
                    resource_type IN (
                        'document', 'thread', 'session'
                    )
                ),

                resource_id TEXT NOT NULL,

                organization_id TEXT NOT NULL,

                owner_user_id TEXT,

                PRIMARY KEY (
                    resource_type,
                    resource_id
                ),

                FOREIGN KEY (
                    organization_id,
                    owner_user_id
                )
                REFERENCES opspilot_security.memberships (
                    organization_id,
                    user_id
                ),

                CHECK (
                    (
                        resource_type = 'document'
                        AND owner_user_id IS NULL
                    )
                    OR
                    (
                        resource_type IN ('thread', 'session')
                        AND owner_user_id IS NOT NULL
                    )
                )
            )
        """)

        conn.execute("""
            REVOKE ALL ON SCHEMA opspilot_security
            FROM PUBLIC,
                 opspilot_reader,
                 opspilot_knowledge,
                 opspilot_checkpoint
        """)

        conn.execute("""
            GRANT USAGE ON SCHEMA opspilot_security
            TO opspilot_auth
        """)

        conn.execute("""
            REVOKE ALL ON ALL TABLES
            IN SCHEMA opspilot_security
            FROM PUBLIC
        """)

        conn.execute("""
            GRANT SELECT ON ALL TABLES
            IN SCHEMA opspilot_security
            TO opspilot_auth
        """)

        database = conn.execute(
            "SELECT current_database()"
        ).fetchone()[0]

        conn.execute(
            sql.SQL(
                "GRANT CONNECT ON DATABASE {} TO {}"
            ).format(
                sql.Identifier(database),
                sql.Identifier(ROLE)
            )
        )

    auth_url = make_conninfo(
        admin_url,
        user=ROLE,
        password=password
    )

    set_key(
        str(ENV_FILE),
        "AUTH_DATABASE_URL",
        auth_url
    )

    if not config.get("AUTH_JWT_SECRET"):

        set_key(
            str(ENV_FILE),
            "AUTH_JWT_SECRET",
            secrets.token_hex(32)
        )

    print("PASS: Authentication schema")
    print("PASS: Restricted authentication role")
    print("PASS: JWT signing secret configured")


def provision_user(email, password, organization, role):

    email = email.strip().lower()

    if (
        not email
        or "@" not in email
        or len(email) > 254
    ):
        raise ValueError("Invalid email")

    if not 12 <= len(password) <= 256:
        raise ValueError(
            "Password must contain 12-256 characters"
        )

    if role not in ROLES:
        raise ValueError("Invalid role")

    if not organization or len(organization) > 128:
        raise ValueError("Invalid organization")

    user_id = uuid4().hex

    password_hash = PasswordHasher().hash(password)

    with admin_connection() as conn:

        conn.execute("""
            INSERT INTO opspilot_security.users
            (user_id, email, password_hash)
            VALUES (%s, %s, %s)
        """, (user_id, email, password_hash))

        conn.execute("""
            INSERT INTO opspilot_security.memberships
            (organization_id, user_id, role)
            VALUES (%s, %s, %s)
        """, (organization, user_id, role))

    return user_id


def register_resource(
    resource_type,
    resource_id,
    organization,
    owner=None
):

    with admin_connection() as conn:

        conn.execute("""
            INSERT INTO opspilot_security.resources
            (
                resource_type,
                resource_id,
                organization_id,
                owner_user_id
            )
            VALUES (%s, %s, %s, %s)
        """, (
            resource_type,
            resource_id,
            organization,
            owner
        ))


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=[
            "setup",
            "create-user",
            "register-resource"
        ]
    )

    parser.add_argument("--email")
    parser.add_argument("--organization")
    parser.add_argument("--role", choices=sorted(ROLES))

    parser.add_argument(
        "--resource-type",
        choices=["document", "thread", "session"]
    )

    parser.add_argument("--resource-id")
    parser.add_argument("--owner")

    args = parser.parse_args()

    if args.command == "setup":

        setup()

    elif args.command == "create-user":

        if not all([
            args.email,
            args.organization,
            args.role
        ]):
            parser.error("Missing user parameters")

        password = getpass("Password: ")

        confirmation = getpass("Confirm password: ")

        if password != confirmation:
            raise ValueError("Passwords do not match")

        user_id = provision_user(
            args.email,
            password,
            args.organization,
            args.role
        )

        print("User created:", user_id)

    else:

        if not all([
            args.resource_type,
            args.resource_id,
            args.organization
        ]):
            parser.error("Missing resource parameters")

        register_resource(
            args.resource_type,
            args.resource_id,
            args.organization,
            args.owner
        )

        print("Resource registered")


if __name__ == "__main__":

    main()
