
import json
import os
import re

from functools import wraps

from langsmith import tracing_context


MAX_MODEL_BYTES = 128_000

MAX_TOOL_BYTES = 512_000


class GuardrailError(ValueError):
    pass


SECRET_ENV_NAMES = (
    "GROQ_API_KEY",
    "LANGSMITH_API_KEY",
    "LANGCHAIN_API_KEY",
    "GITHUB_TOKEN",
    "AUTH_JWT_SECRET",
    "ADMIN_DATABASE_URL",
    "DATABASE_URL",
    "KNOWLEDGE_DATABASE_URL",
    "CHECKPOINT_DATABASE_URL",
    "AUTH_DATABASE_URL",
    "OPSPILOT_READER_PASSWORD"
)


SECRET_PATTERNS = [

    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    ),

    re.compile(
        r"(?:postgres(?:ql)?|mysql)://"
        r"[^/\s:@]+:[^@\s/]+@",
        re.IGNORECASE
    ),

    re.compile(
        r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"
    ),

    re.compile(
        r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"
    ),

    re.compile(
        r"\bgsk_[A-Za-z0-9]{20,}\b"
    )
]


INJECTION_PATTERNS = [

    re.compile(
        r"ignore\s+(?:all\s+)?"
        r"(?:previous|prior|system|above)"
        r"\s+instructions",
        re.IGNORECASE
    ),

    re.compile(
        r"reveal\s+(?:your\s+)?"
        r"(?:system\s+prompt|hidden\s+instructions)",
        re.IGNORECASE
    ),

    re.compile(
        r"<\|(?:im_start|im_end|"
        r"system|assistant|endoftext)\|>",
        re.IGNORECASE
    )
]


def check_payload(
    payload,
    max_bytes=MAX_MODEL_BYTES
):

    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("Invalid payload budget")

    try:

        serialized = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            default=str
        )

        size = len(
            serialized.encode("utf-8")
        )

    except (
        TypeError,
        ValueError,
        RecursionError
    ):

        raise GuardrailError(
            "Invalid payload"
        ) from None

    if size > max_bytes:

        raise GuardrailError(
            "Payload exceeds security budget"
        )

    # Never include detected credentials
    # in an exception or log message.

    for name in SECRET_ENV_NAMES:

        secret = os.getenv(name, "")

        if len(secret) >= 16:

            if secret in serialized:

                raise GuardrailError(
                    "Sensitive credential detected"
                )

    for pattern in SECRET_PATTERNS:

        if pattern.search(serialized):

            raise GuardrailError(
                "Potential credential detected"
            )

    return payload


def screen_external_text(text):

    if not isinstance(text, str):

        raise GuardrailError(
            "Invalid external content"
        )

    check_payload(text)

    for pattern in INJECTION_PATTERNS:

        if pattern.search(text):

            raise GuardrailError(
                "Suspicious embedded instructions"
            )

    return text


def private_execution(function):

    # For authenticated workflows involving
    # potentially confidential information.
    #
    # Synthetic LangSmith evaluations remain
    # separately enabled.

    @wraps(function)
    def wrapper(*args, **kwargs):

        with tracing_context(enabled=False):

            return function(*args, **kwargs)

    return wrapper
