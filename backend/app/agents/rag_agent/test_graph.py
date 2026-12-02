
import unittest

from .graph import (
    build_rag_agent,
    EvidenceGrade,
    QueryRewrite,
    GroundedAnswer,
    Citation
)


DOCUMENT_ID = "a" * 64


DOCUMENT = {
    "chunk_id": "test-chunk",
    "document_id": DOCUMENT_ID,
    "content": (
        "Employees receive 24 days "
        "of paid annual leave."
    ),
    "metadata": {
        "source": "test_policy.md",
        "page": None
    },
    "similarity": 0.85
}


class ControlledModel:

    def __init__(self, responses):

        self.responses = iter(responses)

    def with_structured_output(
        self, *args, **kwargs
    ):

        return self

    def invoke(self, messages):

        return next(self.responses)


def initial_state():

    return {
        "question": "How much vacation is allowed?",
        "document_id": DOCUMENT_ID,
        "attempts": 0,
        "query_history": [],
        "documents": []
    }


def good_answer():

    return GroundedAnswer(
        answer="Employees receive 24 days.",
        citations=[
            Citation(
                evidence_id=0,
                quote="Employees receive 24 days"
            )
        ]
    )


class TestRAGAgent(unittest.TestCase):

    def test_grounded_answer(self):

        model = ControlledModel([
            EvidenceGrade(
                sufficient=True,
                relevant_ids=[0],
                reason="Relevant policy"
            ),
            good_answer()
        ])

        agent = build_rag_agent(
            llm=model,
            search=lambda *a, **kw: [DOCUMENT]
        )

        result = agent.invoke(initial_state())

        self.assertEqual(
            result["status"], "success"
        )

        self.assertEqual(
            len(result["citations"]), 1
        )

    def test_query_rewriting(self):

        calls = []

        def search(query, **kwargs):

            calls.append(query)

            if len(calls) == 1:
                return []

            return [DOCUMENT]

        model = ControlledModel([
            QueryRewrite(
                query="Employee paid annual leave"
            ),
            EvidenceGrade(
                sufficient=True,
                relevant_ids=[0],
                reason="Relevant policy"
            ),
            good_answer()
        ])

        agent = build_rag_agent(
            llm=model,
            search=search
        )

        result = agent.invoke(initial_state())

        self.assertEqual(
            result["status"], "success"
        )

        self.assertEqual(
            result["attempts"], 2
        )

    def test_bounded_retrieval(self):

        model = ControlledModel([
            QueryRewrite(query="Annual leave"),
            QueryRewrite(query="Vacation policy")
        ])

        agent = build_rag_agent(
            llm=model,
            search=lambda *a, **kw: []
        )

        result = agent.invoke(initial_state())

        self.assertEqual(
            result["status"],
            "insufficient_evidence"
        )

        self.assertEqual(
            result["attempts"], 3
        )

    def test_fabricated_citation(self):

        model = ControlledModel([
            EvidenceGrade(
                sufficient=True,
                relevant_ids=[0],
                reason="Relevant policy"
            ),
            GroundedAnswer(
                answer="Employees receive 50 days.",
                citations=[
                    Citation(
                        evidence_id=0,
                        quote="Employees receive 50 days"
                    )
                ]
            )
        ])

        agent = build_rag_agent(
            llm=model,
            search=lambda *a, **kw: [DOCUMENT]
        )

        result = agent.invoke(initial_state())

        self.assertEqual(
            result["status"], "failed"
        )

        self.assertEqual(
            result["citations"], []
        )

    def test_cross_document_rejection(self):

        invalid_document = {
            **DOCUMENT,
            "document_id": "b" * 64
        }

        agent = build_rag_agent(
            llm=ControlledModel([]),
            search=lambda *a, **kw: [
                invalid_document
            ]
        )

        result = agent.invoke(initial_state())

        self.assertEqual(
            result["status"], "failed"
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
