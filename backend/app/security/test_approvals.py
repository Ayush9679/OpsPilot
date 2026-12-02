
import json
import unittest

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from infrastructure.postgres.setup_security import (
    provision_user,
    admin_connection
)

from ..agents.tool_agent.graph import ToolDecision

from .auth import (
    authenticate,
    get_principal,
    AuthorizationError
)

from .approvals import (
    start_request,
    inspect_request,
    decide_request,
    approval_connection,
    claim_decision
)


class ControlledModel:

    def with_structured_output(
        self, *args, **kwargs
    ):

        return self

    async def ainvoke(self, messages):

        return ToolDecision(

            action="call_tool",

            tool_name="export_pdf_report",

            arguments_json=json.dumps({

                "title": "Approval Security Test",

                "summary": "Synthetic data",

                "sections": [
                    {
                        "heading": "Overview",
                        "content": "Test content"
                    }
                ]
            }),

            reason="Controlled test"
        )


class TestApprovals(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.org = "test-" + uuid4().hex

        cls.other_org = "test-" + uuid4().hex

        cls.password = uuid4().hex

        cls.users = []

        def create(role, organization):

            email = uuid4().hex + "@example.com"

            user_id = provision_user(
                email,
                cls.password,
                organization,
                role
            )

            cls.users.append(user_id)

            return authenticate(
                email,
                cls.password,
                organization
            )

        cls.admin = create("admin", cls.org)

        cls.analyst = create("analyst", cls.org)

        cls.viewer = create("viewer", cls.org)

        cls.other = create("admin", cls.other_org)

    @classmethod
    def tearDownClass(cls):

        with approval_connection() as conn:

            conn.execute("""
                DELETE FROM
                    opspilot_checkpoints.approval_requests

                WHERE organization_id = %s
            """, (cls.org,))

        with admin_connection() as conn:

            conn.execute("""
                DELETE FROM opspilot_security.memberships

                WHERE organization_id IN (%s, %s)
            """, (cls.org, cls.other_org))

            for user_id in cls.users:

                conn.execute("""
                    DELETE FROM opspilot_security.users

                    WHERE user_id = %s
                """, (user_id,))

    def pending(self):

        result = start_request(
            self.analyst,
            "Generate synthetic PDF",
            llm=ControlledModel()
        )

        self.assertEqual(
            result["status"],
            "awaiting_approval"
        )

        return result

    def decide(self, token, request, approved=True):

        return decide_request(
            token,
            request["thread_id"],
            request["fingerprint"],
            approved
        )

    def test_viewer_cannot_start(self):

        with self.assertRaises(AuthorizationError):

            start_request(
                self.viewer,
                "Generate report",
                llm=ControlledModel()
            )

    def test_analyst_cannot_approve(self):

        request = self.pending()

        with self.assertRaises(AuthorizationError):

            self.decide(self.analyst, request)

    def test_cross_organization_denied(self):

        request = self.pending()

        with self.assertRaises(AuthorizationError):

            inspect_request(
                self.other,
                request["thread_id"]
            )

        with self.assertRaises(AuthorizationError):

            self.decide(self.other, request)

    def test_tampered_fingerprint(self):

        request = self.pending()

        request["fingerprint"] = "0" * 64

        with self.assertRaises(AuthorizationError):

            self.decide(self.admin, request)

    def test_expired_approval(self):

        request = self.pending()

        with approval_connection() as conn:

            conn.execute("""
                UPDATE
                    opspilot_checkpoints.approval_requests

                SET expires_at =
                    NOW() - INTERVAL '1 minute'

                WHERE thread_id = %s
            """, (request["thread_id"],))

        with self.assertRaises(AuthorizationError):

            self.decide(self.admin, request)

    def test_rejection(self):

        request = self.pending()

        with patch(
            "backend.app.agents.tool_agent.graph."
            "execute_validated_tool"
        ) as executor:

            result = self.decide(
                self.admin,
                request,
                False
            )

            self.assertEqual(
                result["status"],
                "rejected"
            )

            executor.assert_not_called()

    def test_approval_and_replay_protection(self):

        request = self.pending()

        with patch(
            "backend.app.agents.tool_agent.graph."
            "execute_validated_tool"
        ) as executor:

            executor.return_value = {
                "success": True,
                "tool_name": "export_pdf_report",
                "result": {"synthetic": True}
            }

            result = self.decide(
                self.admin,
                request
            )

            self.assertEqual(
                result["status"],
                "success"
            )

            with self.assertRaises(AuthorizationError):

                self.decide(
                    self.admin,
                    request
                )

            executor.assert_awaited_once()

        record = inspect_request(
            self.admin,
            request["thread_id"]
        )

        self.assertEqual(
            record["status"],
            "completed"
        )

    def test_concurrent_decision_claim(self):

        request = self.pending()

        principal = get_principal(self.admin)

        def claim():

            try:

                claim_decision(
                    principal,
                    request["thread_id"],
                    request["fingerprint"],
                    True
                )

                return True

            except AuthorizationError:

                return False

        with ThreadPoolExecutor(
            max_workers=2
        ) as pool:

            futures = [
                pool.submit(claim)
                for _ in range(2)
            ]

            results = [
                future.result()
                for future in futures
            ]

        self.assertEqual(
            results.count(True), 1
        )

        self.assertEqual(
            results.count(False), 1
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
