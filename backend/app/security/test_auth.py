
import unittest

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from infrastructure.postgres.setup_security import (
    provision_user,
    register_resource,
    admin_connection
)

from .auth import (
    authenticate,
    get_principal,
    require_permission,
    require_resource,
    AuthenticationError,
    AuthorizationError,
    signing_key,
    ISSUER,
    AUDIENCE
)


class TestAuth(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.org = "test-" + uuid4().hex

        cls.other_org = "test-" + uuid4().hex

        cls.password = uuid4().hex

        cls.admin_email = (
            uuid4().hex + "@example.com"
        )

        cls.viewer_email = (
            uuid4().hex + "@example.com"
        )

        cls.other_email = (
            uuid4().hex + "@example.com"
        )

        cls.admin_id = provision_user(
            cls.admin_email,
            cls.password,
            cls.org,
            "admin"
        )

        cls.viewer_id = provision_user(
            cls.viewer_email,
            cls.password,
            cls.org,
            "viewer"
        )

        cls.other_id = provision_user(
            cls.other_email,
            cls.password,
            cls.other_org,
            "admin"
        )

        cls.document = uuid4().hex

        cls.thread = uuid4().hex

        register_resource(
            "document",
            cls.document,
            cls.org
        )

        register_resource(
            "thread",
            cls.thread,
            cls.org,
            cls.admin_id
        )

        cls.admin_token = authenticate(
            cls.admin_email,
            cls.password,
            cls.org
        )

        cls.viewer_token = authenticate(
            cls.viewer_email,
            cls.password,
            cls.org
        )

        cls.other_token = authenticate(
            cls.other_email,
            cls.password,
            cls.other_org
        )

    @classmethod
    def tearDownClass(cls):

        # Remove only synthetic records belonging
        # to this test run.

        with admin_connection() as conn:

            for organization in [
                cls.org,
                cls.other_org
            ]:

                conn.execute("""
                    DELETE FROM opspilot_security.resources
                    WHERE organization_id = %s
                """, (organization,))

                conn.execute("""
                    DELETE FROM opspilot_security.memberships
                    WHERE organization_id = %s
                """, (organization,))

            for user_id in [
                cls.admin_id,
                cls.viewer_id,
                cls.other_id
            ]:

                conn.execute("""
                    DELETE FROM opspilot_security.users
                    WHERE user_id = %s
                """, (user_id,))

    def test_valid_authentication(self):

        principal = get_principal(
            self.admin_token
        )

        self.assertEqual(principal.role, "admin")

        self.assertEqual(
            principal.user_id,
            self.admin_id
        )

    def test_invalid_password(self):

        with self.assertRaises(AuthenticationError):

            authenticate(
                self.admin_email,
                "incorrect-password",
                self.org
            )

    def test_invalid_organization(self):

        with self.assertRaises(AuthenticationError):

            authenticate(
                self.admin_email,
                self.password,
                self.other_org
            )

    def test_tampered_token(self):

        parts = self.admin_token.split(".")

        replacement = (
            "A" if parts[2][0] != "A" else "B"
        )

        parts[2] = replacement + parts[2][1:]

        with self.assertRaises(AuthenticationError):

            get_principal(".".join(parts))

    def test_expired_token(self):

        now = datetime.now(timezone.utc)

        token = jwt.encode(
            {
                "sub": self.admin_id,
                "org": self.org,
                "iss": ISSUER,
                "aud": AUDIENCE,
                "jti": uuid4().hex,
                "iat": now - timedelta(minutes=30),
                "nbf": now - timedelta(minutes=30),
                "exp": now - timedelta(minutes=15)
            },
            signing_key(),
            algorithm="HS256"
        )

        with self.assertRaises(AuthenticationError):

            get_principal(token)

    def test_admin_permission(self):

        principal = get_principal(
            self.admin_token
        )

        require_permission(
            principal,
            "approval:decide"
        )

    def test_viewer_permission_denied(self):

        principal = get_principal(
            self.viewer_token
        )

        with self.assertRaises(AuthorizationError):

            require_permission(
                principal,
                "approval:decide"
            )

    def test_authorized_document(self):

        principal = get_principal(
            self.viewer_token
        )

        require_permission(
            principal,
            "rag:read"
        )

        self.assertTrue(
            require_resource(
                principal,
                "document",
                self.document
            )
        )

    def test_cross_organization_denied(self):

        principal = get_principal(
            self.other_token
        )

        with self.assertRaises(AuthorizationError):

            require_resource(
                principal,
                "document",
                self.document
            )

    def test_private_thread_denied(self):

        principal = get_principal(
            self.viewer_token
        )

        with self.assertRaises(AuthorizationError):

            require_resource(
                principal,
                "thread",
                self.thread
            )

    def test_thread_owner_allowed(self):

        principal = get_principal(
            self.admin_token
        )

        self.assertTrue(
            require_resource(
                principal,
                "thread",
                self.thread
            )
        )

    def test_unknown_resource_denied(self):

        principal = get_principal(
            self.admin_token
        )

        with self.assertRaises(AuthorizationError):

            require_resource(
                principal,
                "document",
                uuid4().hex
            )

    def test_revoked_membership(self):

        with admin_connection() as conn:

            conn.execute("""
                UPDATE opspilot_security.memberships

                SET active = FALSE

                WHERE organization_id = %s

                AND user_id = %s
            """, (self.org, self.viewer_id))

        try:

            with self.assertRaises(AuthenticationError):

                get_principal(
                    self.viewer_token
                )

        finally:

            with admin_connection() as conn:

                conn.execute("""
                    UPDATE opspilot_security.memberships

                    SET active = TRUE

                    WHERE organization_id = %s

                    AND user_id = %s
                """, (self.org, self.viewer_id))


if __name__ == "__main__":

    unittest.main(verbosity=2)
