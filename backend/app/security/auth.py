
import os

from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from functools import lru_cache
from uuid import uuid4

import jwt
import psycopg

from psycopg.rows import dict_row
from dotenv import load_dotenv

from argon2 import PasswordHasher

from argon2.exceptions import (
    VerificationError,
    InvalidHashError
)


ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env")


ISSUER = "opspilot"
AUDIENCE = "opspilot-api"
TOKEN_LIFETIME = 15

PASSWORD_HASHER = PasswordHasher()


PERMISSIONS = {

    "viewer": frozenset({
        "sql:read",
        "rag:read"
    }),

    "analyst": frozenset({
        "sql:read",
        "rag:read",
        "tool:use",
        "report:draft"
    }),

    "admin": frozenset({
        "sql:read",
        "rag:read",
        "tool:use",
        "report:draft",
        "approval:decide",
        "memory:manage"
    })
}


class AuthenticationError(Exception):
    pass


class AuthorizationError(Exception):
    pass


@dataclass(frozen=True)
class Principal:

    user_id: str
    organization_id: str
    role: str


def signing_key():

    key = os.getenv("AUTH_JWT_SECRET", "")

    if len(key) < 32:
        raise RuntimeError(
            "JWT signing secret is missing or too short"
        )

    return key


@contextmanager
def auth_connection():

    url = os.getenv("AUTH_DATABASE_URL")

    if not url:
        raise RuntimeError(
            "Auth database URL missing"
        )

    with psycopg.connect(
        url,
        row_factory=dict_row,
        connect_timeout=10
    ) as conn:

        conn.read_only = True

        identity = conn.execute(
            "SELECT current_user AS role"
        ).fetchone()

        if identity["role"] != "opspilot_auth":
            raise RuntimeError(
                "Unexpected authentication database role"
            )

        yield conn


@lru_cache(maxsize=1)
def dummy_password_hash():

    return PASSWORD_HASHER.hash(
        uuid4().hex
    )


def authenticate(email, password, organization):

    if not all(
        isinstance(value, str)
        for value in [email, password, organization]
    ):
        raise AuthenticationError("Invalid credentials")

    if (
        len(email) > 254
        or len(password) > 256
        or len(organization) > 128
        or not password
    ):
        raise AuthenticationError("Invalid credentials")

    with auth_connection() as conn:

        user = conn.execute("""
            SELECT
                u.user_id,
                u.password_hash,
                u.active AS user_active,
                m.active AS membership_active

            FROM opspilot_security.users u

            JOIN opspilot_security.memberships m
                ON m.user_id = u.user_id

            WHERE u.email = %s
                AND m.organization_id = %s
        """, (
            email.strip().lower(),
            organization
        )).fetchone()

    stored_hash = (
        user["password_hash"]
        if user
        else dummy_password_hash()
    )

    try:

        valid = PASSWORD_HASHER.verify(
            stored_hash,
            password
        )

    except (VerificationError, InvalidHashError):

        valid = False

    if (
        not valid
        or not user
        or not user["user_active"]
        or not user["membership_active"]
    ):
        raise AuthenticationError("Invalid credentials")

    now = datetime.now(timezone.utc)

    claims = {

        "sub": user["user_id"],

        "org": organization,

        "iss": ISSUER,

        "aud": AUDIENCE,

        "iat": now,

        "nbf": now,

        "exp": now + timedelta(
            minutes=TOKEN_LIFETIME
        ),

        "jti": uuid4().hex
    }

    return jwt.encode(
        claims,
        signing_key(),
        algorithm="HS256"
    )


def get_principal(token):

    if not isinstance(token, str) or len(token) > 4096:
        raise AuthenticationError("Invalid access token")

    try:

        claims = jwt.decode(
            token,
            signing_key(),

            algorithms=["HS256"],

            issuer=ISSUER,

            audience=AUDIENCE,

            options={
                "require": [
                    "sub",
                    "org",
                    "iss",
                    "aud",
                    "iat",
                    "nbf",
                    "exp",
                    "jti"
                ]
            }
        )

    except jwt.InvalidTokenError:

        raise AuthenticationError(
            "Invalid or expired access token"
        ) from None

    if (
        not isinstance(claims["org"], str)
        or not isinstance(claims["sub"], str)
    ):
        raise AuthenticationError("Invalid token identity")

    # Never trust roles supplied in a JWT or request.
    # Retrieve current membership from PostgreSQL.

    with auth_connection() as conn:

        membership = conn.execute("""
            SELECT m.role

            FROM opspilot_security.memberships m

            JOIN opspilot_security.users u
                ON u.user_id = m.user_id

            WHERE m.user_id = %s

                AND m.organization_id = %s

                AND m.active = TRUE

                AND u.active = TRUE
        """, (
            claims["sub"],
            claims["org"]
        )).fetchone()

    if (
        not membership
        or membership["role"] not in PERMISSIONS
    ):
        raise AuthenticationError(
            "Inactive or invalid membership"
        )

    return Principal(
        user_id=claims["sub"],
        organization_id=claims["org"],
        role=membership["role"]
    )


def require_permission(principal, permission):

    allowed = PERMISSIONS.get(
        principal.role,
        frozenset()
    )

    if permission not in allowed:

        raise AuthorizationError(
            "Permission denied"
        )


def require_resource(
    principal,
    resource_type,
    resource_id
):

    if resource_type not in {
        "document",
        "thread",
        "session"
    }:
        raise AuthorizationError(
            "Unsupported resource"
        )

    if (
        not isinstance(resource_id, str)
        or not resource_id
        or len(resource_id) > 128
    ):
        raise AuthorizationError(
            "Invalid resource"
        )

    with auth_connection() as conn:

        resource = conn.execute("""
            SELECT
                organization_id,
                owner_user_id

            FROM opspilot_security.resources

            WHERE resource_type = %s

                AND resource_id = %s

                AND organization_id = %s
        """, (
            resource_type,
            resource_id,
            principal.organization_id
        )).fetchone()

    if not resource:

        raise AuthorizationError(
            "Resource access denied"
        )

    # Documents are shared within an organization.
    # Threads and sessions remain private to owners.

    if (
        resource_type != "document"
        and resource["owner_user_id"]
            != principal.user_id
    ):

        raise AuthorizationError(
            "Resource access denied"
        )

    return True
