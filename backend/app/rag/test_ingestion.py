
import tempfile
import unittest

from pathlib import Path

from reportlab.pdfgen import canvas

from .chunking import chunk_text
from .ingestion import ingest_document


class TestIngestion(unittest.TestCase):

    def test_chunking(self):

        chunks = chunk_text(
            "a" * 2500,
            chunk_size=1000,
            overlap=150
        )

        self.assertEqual(len(chunks), 3)

        self.assertTrue(
            all(
                len(chunk["text"]) <= 1000
                for chunk in chunks
            )
        )

    def test_overlap(self):

        chunks = chunk_text(
            "abcdefghij" * 200,
            chunk_size=500,
            overlap=100
        )

        self.assertEqual(
            chunks[0]["text"][-100:],
            chunks[1]["text"][:100]
        )

    def test_txt_and_markdown(self):

        with tempfile.TemporaryDirectory() as directory:

            for extension in [".txt", ".md"]:

                path = (
                    Path(directory)
                    / f"policy{extension}"
                )

                path.write_text(
                    "Employees receive annual leave.",
                    encoding="utf-8"
                )

                result = ingest_document(path)

                self.assertGreater(
                    result["chunk_count"], 0
                )

                self.assertEqual(
                    result["chunks"][0]["metadata"]["source"],
                    path.name
                )

    def test_pdf_page_metadata(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "policy.pdf"

            pdf = canvas.Canvas(str(path))

            pdf.drawString(
                50, 750, "Refund Policy"
            )

            pdf.showPage()

            pdf.drawString(
                50, 750, "Returns within 30 days."
            )

            pdf.save()

            result = ingest_document(path)

            self.assertEqual(
                result["page_count"], 2
            )

            pages = {
                chunk["metadata"]["page"]
                for chunk in result["chunks"]
            }

            self.assertEqual(pages, {1, 2})

    def test_deterministic_identity(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "policy.txt"

            path.write_text(
                "Business knowledge document",
                encoding="utf-8"
            )

            first = ingest_document(path)

            second = ingest_document(path)

            self.assertEqual(
                first["document_id"],
                second["document_id"]
            )

            self.assertEqual(
                first["chunks"][0]["chunk_id"],
                second["chunks"][0]["chunk_id"]
            )

    def test_empty_document(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "empty.txt"

            path.write_text("", encoding="utf-8")

            with self.assertRaises(ValueError):

                ingest_document(path)

    def test_unsupported_format(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "test.exe"

            path.write_bytes(b"test")

            with self.assertRaises(ValueError):

                ingest_document(path)

    def test_invalid_overlap(self):

        with self.assertRaises(ValueError):

            chunk_text(
                "Example",
                chunk_size=100,
                overlap=100
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
