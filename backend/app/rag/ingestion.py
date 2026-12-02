
import argparse
import hashlib
import json

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from .chunking import chunk_text


SUPPORTED_FORMATS = {
    ".pdf",
    ".txt",
    ".md"
}

MAX_FILE_BYTES = 20 * 1024 * 1024

MAX_PDF_PAGES = 500

MAX_EXTRACTED_CHARS = 2_000_000

CHUNKING_VERSION = "v1"


def extract_pages(data, extension):

    if extension in {".txt", ".md"}:

        return [
            {
                "page": None,
                "text": data.decode("utf-8-sig")
            }
        ]

    if extension == ".pdf":

        reader = PdfReader(
            BytesIO(data)
        )

        if reader.is_encrypted:
            raise ValueError(
                "Encrypted PDFs are not supported"
            )

        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError(
                "PDF exceeds maximum page limit"
            )

        pages = []

        total_chars = 0

        for index, page in enumerate(reader.pages):

            text = page.extract_text() or ""

            total_chars += len(text)

            if total_chars > MAX_EXTRACTED_CHARS:
                raise ValueError(
                    "Extracted text exceeds size limit"
                )

            pages.append({
                "page": index + 1,
                "text": text
            })

        return pages

    raise ValueError(
        "Unsupported document format"
    )


def ingest_document(
    file_path,
    chunk_size=1000,
    overlap=150
):

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            "Document not found"
        )

    extension = path.suffix.lower()

    if extension not in SUPPORTED_FORMATS:
        raise ValueError(
            "Unsupported document format"
        )

    # Bounded file reading

    with path.open("rb") as file:

        data = file.read(
            MAX_FILE_BYTES + 1
        )

    if len(data) > MAX_FILE_BYTES:
        raise ValueError(
            "Document exceeds maximum file size"
        )

    if not data:
        raise ValueError("Document is empty")

    # Deterministic content fingerprint

    document_id = hashlib.sha256(
        extension.encode() + b"\0" + data
    ).hexdigest()

    pages = extract_pages(
        data,
        extension
    )

    if sum(
        len(page["text"])
        for page in pages
    ) > MAX_EXTRACTED_CHARS:

        raise ValueError(
            "Extracted text exceeds size limit"
        )

    chunks = []

    skipped_pages = []

    for page in pages:

        page_chunks = chunk_text(
            page["text"],
            chunk_size=chunk_size,
            overlap=overlap
        )

        if not page_chunks:

            skipped_pages.append(
                page["page"]
            )

            continue

        for chunk in page_chunks:

            identity = (
                f"{document_id}:"
                f"{CHUNKING_VERSION}:"
                f"{chunk_size}:{overlap}:"
                f"{page['page']}:"
                f"{chunk['start_char']}:"
                f"{chunk['end_char']}"
            )

            chunk_id = hashlib.sha256(
                identity.encode()
            ).hexdigest()

            chunks.append({

                "chunk_id": chunk_id,

                "document_id": document_id,

                "text": chunk["text"],

                "metadata": {
                    "source": path.name,
                    "file_type": extension,
                    "page": page["page"],
                    "chunk_index": len(chunks),
                    "start_char": chunk["start_char"],
                    "end_char": chunk["end_char"],
                    "chunking_version": CHUNKING_VERSION
                }
            })

    if not chunks:

        raise ValueError(
            "No extractable document text found"
        )

    return {
        "document_id": document_id,
        "filename": path.name,
        "file_type": extension,
        "page_count": (
            len(pages)
            if extension == ".pdf"
            else None
        ),
        "chunk_count": len(chunks),
        "skipped_pages": skipped_pages,
        "chunks": chunks
    }


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("file_path")

    args = parser.parse_args()

    result = ingest_document(
        args.file_path
    )

    print("Document ingestion successful")

    print("Filename:", result["filename"])

    print("Pages:", result["page_count"])

    print("Chunks:", result["chunk_count"])

    print("Skipped pages:", result["skipped_pages"])

    print("\nFirst chunk metadata:")

    print(json.dumps(
        result["chunks"][0]["metadata"],
        indent=2
    ))
