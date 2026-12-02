
import re

from uuid import uuid4

from ..rag.vector_store import (
    get_knowledge_connection
)


def validate_identifier(value):

    if (
        not isinstance(value, str)
        or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,128}",
            value
        )
    ):
        raise ValueError("Invalid identifier")

    return value


def validate_text(value, max_length):

    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > max_length
        or "\x00" in value
    ):
        raise ValueError("Invalid memory text")

    return value.strip()


def validate_scope(
    organization_id,
    user_id,
    session_id,
    document_id
):

    for value in [
        organization_id,
        user_id,
        session_id
    ]:

        validate_identifier(value)

    if (
        not isinstance(document_id, str)
        or not re.fullmatch(
            r"[a-f0-9]{64}", document_id
        )
    ):
        raise ValueError("Invalid document ID")


def save_turn(
    organization_id,
    user_id,
    session_id,
    document_id,
    question,
    answer,
    status="success"
):

    validate_scope(
        organization_id,
        user_id,
        session_id,
        document_id
    )

    question = validate_text(question, 4000)

    answer = validate_text(answer, 16000)

    if status not in {
        "success",
        "insufficient_evidence"
    }:
        raise ValueError("Invalid turn status")

    turn_id = uuid4().hex

    with get_knowledge_connection() as conn:

        conn.execute(
            """
            INSERT INTO
                opspilot_knowledge.conversation_turns

            (
                turn_id,
                organization_id,
                user_id,
                session_id,
                document_id,
                question,
                answer,
                status
            )

            VALUES (
                %s, %s, %s, %s,
                %s, %s, %s, %s
            )
            """,
            (
                turn_id,
                organization_id,
                user_id,
                session_id,
                document_id,
                question,
                answer,
                status
            )
        )

    return turn_id


def get_recent_turns(
    organization_id,
    user_id,
    session_id,
    document_id,
    limit=5
):

    validate_scope(
        organization_id,
        user_id,
        session_id,
        document_id
    )

    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Invalid memory limit")

    with get_knowledge_connection(
        read_only=True
    ) as conn:

        rows = conn.execute(
            """
            SELECT
                turn_id,
                question,
                answer,
                status,
                created_at

            FROM opspilot_knowledge.conversation_turns

            WHERE organization_id = %s

              AND user_id = %s

              AND session_id = %s

              AND document_id = %s

            ORDER BY created_at DESC, turn_id DESC

            LIMIT %s
            """,
            (
                organization_id,
                user_id,
                session_id,
                document_id,
                limit
            )
        ).fetchall()

    # Return the latest turns in chronological order.

    return list(reversed(rows))


def remember_organization(
    organization_id,
    user_id,
    key,
    value,
    confirmed=False
):

    # Only trusted application code can confirm
    # an organizational memory write.

    if confirmed is not True:
        raise PermissionError(
            "Explicit memory confirmation required"
        )

    validate_identifier(organization_id)
    validate_identifier(user_id)
    validate_identifier(key)

    value = validate_text(value, 2000)

    with get_knowledge_connection() as conn:

        result = conn.execute(
            """
            INSERT INTO
                opspilot_knowledge.organization_memory

            (
                organization_id,
                memory_key,
                memory_value,
                created_by
            )

            VALUES (%s, %s, %s, %s)

            ON CONFLICT (
                organization_id,
                memory_key
            )

            DO NOTHING
            """,
            (
                organization_id,
                key,
                value,
                user_id
            )
        )

        inserted = result.rowcount == 1

    return {
        "key": key,
        "status": (
            "saved"
            if inserted
            else "already_exists"
        )
    }


def recall_organization(
    organization_id,
    key
):

    validate_identifier(organization_id)

    validate_identifier(key)

    with get_knowledge_connection(
        read_only=True
    ) as conn:

        return conn.execute(
            """
            SELECT
                memory_key,
                memory_value,
                created_by,
                created_at

            FROM opspilot_knowledge.organization_memory

            WHERE organization_id = %s

              AND memory_key = %s
            """,
            (
                organization_id,
                key
            )
        ).fetchone()


def get_organization_memory(
    organization_id,
    limit=10
):

    validate_identifier(organization_id)

    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Invalid memory limit")

    with get_knowledge_connection(
        read_only=True
    ) as conn:

        return conn.execute(
            """
            SELECT
                memory_key,
                memory_value

            FROM opspilot_knowledge.organization_memory

            WHERE organization_id = %s

            ORDER BY created_at DESC, memory_key

            LIMIT %s
            """,
            (
                organization_id,
                limit
            )
        ).fetchall()


def build_memory_context(
    organization_id,
    user_id,
    session_id,
    document_id
):

    turns = get_recent_turns(
        organization_id,
        user_id,
        session_id,
        document_id,
        limit=5
    )

    preferences = get_organization_memory(
        organization_id,
        limit=5
    )

    return {

        "conversation_history": [
            {
                "question": item["question"][:1000],
                "answer": item["answer"][:1000],
                "status": item["status"]
            }

            for item in turns
        ],

        "organization_memory": [
            {
                "key": item["memory_key"],
                "value": item["memory_value"][:500]
            }

            for item in preferences
        ]
    }
