
import argparse
import json
import os

from pathlib import Path
from contextlib import contextmanager

import psycopg

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from pgvector.psycopg import register_vector

from dotenv import load_dotenv

from .ingestion import ingest_document

from .embeddings import (
    MODEL_NAME,
    generate_embeddings,
    embed_query
)


ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env")


@contextmanager
def get_knowledge_connection(read_only=False):

    url = os.getenv("KNOWLEDGE_DATABASE_URL")

    if not url:
        raise RuntimeError(
            "Knowledge database URL missing"
        )

    with psycopg.connect(
        url,
        connect_timeout=10,
        row_factory=dict_row
    ) as conn:

        conn.read_only = read_only

        conn.execute(
            "SET LOCAL search_path = pg_catalog, public"
        )

        identity = conn.execute(
            "SELECT current_user AS role"
        ).fetchone()

        if identity["role"] != "opspilot_knowledge":

            raise RuntimeError(
                "Unexpected knowledge database role"
            )

        register_vector(conn)

        yield conn


def index_document(
    file_path,
    chunk_size=700
):

    # Use smaller chunks to reduce the risk of
    # exceeding the embedding model token limit.

    document = ingest_document(
        file_path,
        chunk_size=chunk_size,
        overlap=min(100, chunk_size // 5)
    )

    chunks = document["chunks"]

    if len(chunks) > 5000:
        raise ValueError(
            "Document exceeds indexing chunk limit"
        )

    texts = [
        chunk["text"]
        for chunk in chunks
    ]

    embeddings = generate_embeddings(texts)

    rows = []

    for chunk, embedding in zip(
        chunks,
        embeddings
    ):

        rows.append((

            chunk["chunk_id"],

            chunk["document_id"],

            chunk["text"],

            Jsonb(chunk["metadata"]),

            MODEL_NAME,

            embedding
        ))

    with get_knowledge_connection() as conn:

        with conn.cursor() as cursor:

            cursor.executemany(
                """
                INSERT INTO opspilot_knowledge.chunks
                (
                    chunk_id,
                    document_id,
                    content,
                    metadata,
                    embedding_model,
                    embedding
                )

                VALUES (%s, %s, %s, %s, %s, %s)

                ON CONFLICT (chunk_id)
                DO NOTHING
                """,
                rows
            )

            inserted = cursor.rowcount

    return {

        "status": "indexed",

        "document_id": document["document_id"],

        "filename": document["filename"],

        "total_chunks": len(chunks),

        "inserted_chunks": inserted,

        "skipped_duplicates": (
            len(chunks) - inserted
        )
    }


def semantic_search(
    query: str,
    top_k: int = 5,
    document_id: str | None = None
):

    if not isinstance(query, str):
        raise ValueError("Invalid search query")

    if not query.strip() or len(query) > 2000:
        raise ValueError("Invalid search query length")

    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise ValueError("Invalid top_k")

    embedding = embed_query(query)

    with get_knowledge_connection(
        read_only=True
    ) as conn:

        results = conn.execute(
            """
            SELECT
                chunk_id,
                document_id,
                content,
                metadata,

                1 - (embedding <=> %s)
                    AS similarity

            FROM opspilot_knowledge.chunks

            WHERE embedding_model = %s

              AND (
                  %s::text IS NULL
                  OR document_id = %s
              )

            ORDER BY embedding <=> %s

            LIMIT %s
            """,
            (
                embedding,
                MODEL_NAME,
                document_id,
                document_id,
                embedding,
                top_k
            )
        ).fetchall()

    return results


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    commands = parser.add_subparsers(
        dest="command",
        required=True
    )

    index_parser = commands.add_parser("index")

    index_parser.add_argument("file_path")

    index_parser.add_argument(
        "--chunk-size",
        type=int,
        default=700
    )

    search_parser = commands.add_parser("search")

    search_parser.add_argument("query")

    search_parser.add_argument(
        "--top-k",
        type=int,
        default=5
    )

    args = parser.parse_args()

    if args.command == "index":

        result = index_document(
            args.file_path,
            chunk_size=args.chunk_size
        )

    else:

        result = semantic_search(
            args.query,
            top_k=args.top_k
        )

    print(json.dumps(
        result,
        indent=2,
        default=str,
        ensure_ascii=False
    ))
