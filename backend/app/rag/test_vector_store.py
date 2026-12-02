
import tempfile
import unittest

from pathlib import Path

import numpy as np

from .embeddings import generate_embeddings

from .vector_store import (
    index_document,
    semantic_search,
    get_knowledge_connection
)


class TestVectorStore(unittest.TestCase):

    def test_embedding_dimension(self):

        embeddings = generate_embeddings([
            "Employee leave policy"
        ])

        self.assertEqual(
            embeddings.shape,
            (1, 384)
        )

    def test_normalized_embedding(self):

        embeddings = generate_embeddings([
            "Annual leave entitlement"
        ])

        self.assertAlmostEqual(
            float(np.linalg.norm(embeddings[0])),
            1.0,
            places=5
        )

    def test_semantic_similarity(self):

        vectors = generate_embeddings([

            "Employees get paid vacation",

            "Staff receive annual leave",

            "Warehouse laptop inventory"
        ])

        related = vectors[0] @ vectors[1]

        unrelated = vectors[0] @ vectors[2]

        self.assertGreater(
            related,
            unrelated
        )

    def test_index_search_and_duplicates(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "rag_test.txt"

            path.write_text(
                (
                    "Employees receive 24 days "
                    "of paid annual leave per year."
                ),
                encoding="utf-8"
            )

            first = index_document(path)

            second = index_document(path)

            self.assertEqual(
                second["inserted_chunks"],
                0
            )

            results = semantic_search(
                "How many vacation days "
                "do employees receive?",
                top_k=1,
                document_id=first["document_id"]
            )

            self.assertEqual(
                len(results),
                1
            )

            self.assertIn(
                "24 days",
                results[0]["content"]
            )

            self.assertEqual(
                results[0]["metadata"]["source"],
                "rag_test.txt"
            )

    def test_read_only_retrieval(self):

        with get_knowledge_connection(
            read_only=True
        ) as conn:

            result = conn.execute(
                """
                SELECT current_setting(
                    'transaction_read_only'
                ) AS read_only
                """
            ).fetchone()

            self.assertEqual(
                result["read_only"],
                "on"
            )

    def test_invalid_top_k(self):

        with self.assertRaises(ValueError):

            semantic_search(
                "Employee leave",
                top_k=0
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
