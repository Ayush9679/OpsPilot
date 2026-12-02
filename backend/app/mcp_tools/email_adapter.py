
import re


def prepare_email(
    recipient: str,
    subject: str,
    body: str
) -> dict:

    recipient = recipient.strip()
    subject = subject.strip()
    body = body.strip()

    if not re.fullmatch(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        recipient
    ):
        raise ValueError("Invalid recipient email")

    if not subject or len(subject) > 200:
        raise ValueError("Invalid email subject")

    if "\n" in subject or "\r" in subject:
        raise ValueError("Invalid subject header")

    if not body or len(body) > 20000:
        raise ValueError("Invalid email body")

    return {
        "type": "email_draft",
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "status": "draft",
        "approval_required": True,
        "sent": False
    }
