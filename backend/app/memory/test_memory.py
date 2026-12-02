
import unittest

from uuid import uuid4

from .store import (
    save_turn,
    get_recent_turns,
    remember_organization,
    recall_organization,
    build_memory_context
)

from .session import (
    resolve_question,
    ResolvedQuestion
)


DOCUMENT_ID = "a" * 64


class ControlledModel:

    def with_structured_output(
        self, *args, **kwargs
    ):
        return self

    def invoke(self, messages):

        return ResolvedQuestion(
            question=(
                "Who approves employee "
                "annual leave requests?"
            )
        )


class TestMemory(unittest.TestCase):

    def setUp(self):

        self.org = "test-" + uuid4().hex

        self.user = "employee-a"

        self.session = "session-a"

        self.scope = (
            self.org,
            self.user,
            self.session,
            DOCUMENT_ID
        )

    def add_turn(self):

        return save_turn(
            *self.scope,
            question="How much annual leave?",
            answer="24 days."
        )

    def test_persistent_conversation(self):

        turn_id = self.add_turn()

        turns = get_recent_turns(
            *self.scope
        )

        self.assertEqual(len(turns), 1)

        self.assertEqual(
            turns[0]["turn_id"],
            turn_id
        )

        self.assertEqual(
            turns[0]["answer"],
            "24 days."
        )

    def test_user_isolation(self):

        self.add_turn()

        turns = get_recent_turns(
            self.org,
            "employee-b",
            self.session,
            DOCUMENT_ID
        )

        self.assertEqual(turns, [])

    def test_session_isolation(self):

        self.add_turn()

        turns = get_recent_turns(
            self.org,
            self.user,
            "session-b",
            DOCUMENT_ID
        )

        self.assertEqual(turns, [])

    def test_organization_isolation(self):

        self.add_turn()

        turns = get_recent_turns(
            "different-organization",
            self.user,
            self.session,
            DOCUMENT_ID
        )

        self.assertEqual(turns, [])

    def test_document_isolation(self):

        self.add_turn()

        turns = get_recent_turns(
            self.org,
            self.user,
            self.session,
            "b" * 64
        )

        self.assertEqual(turns, [])

    def test_organization_memory(self):

        result = remember_organization(
            self.org,
            self.user,
            "report_format",
            "PDF",
            confirmed=True
        )

        self.assertEqual(
            result["status"],
            "saved"
        )

        memory = recall_organization(
            self.org,
            "report_format"
        )

        self.assertEqual(
            memory["memory_value"],
            "PDF"
        )

        self.assertIsNone(
            recall_organization(
                "different-organization",
                "report_format"
            )
        )

    def test_unconfirmed_write_blocked(self):

        with self.assertRaises(PermissionError):

            remember_organization(
                self.org,
                self.user,
                "report_format",
                "PDF"
            )

    def test_memory_overwrite_blocked(self):

        remember_organization(
            self.org,
            self.user,
            "report_format",
            "PDF",
            confirmed=True
        )

        result = remember_organization(
            self.org,
            self.user,
            "report_format",
            "CSV",
            confirmed=True
        )

        self.assertEqual(
            result["status"],
            "already_exists"
        )

        memory = recall_organization(
            self.org,
            "report_format"
        )

        self.assertEqual(
            memory["memory_value"],
            "PDF"
        )

    def test_context_assembly(self):

        self.add_turn()

        remember_organization(
            self.org,
            self.user,
            "report_format",
            "PDF",
            confirmed=True
        )

        context = build_memory_context(
            *self.scope
        )

        self.assertEqual(
            len(context["conversation_history"]),
            1
        )

        self.assertEqual(
            len(context["organization_memory"]),
            1
        )

    def test_followup_resolution(self):

        context = {
            "conversation_history": [
                {
                    "question": "How much annual leave?",
                    "answer": "24 days.",
                    "status": "success"
                }
            ],
            "organization_memory": []
        }

        result = resolve_question(
            "Who approves it?",
            context,
            llm=ControlledModel()
        )

        self.assertEqual(
            result,
            "Who approves employee annual leave requests?"
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
