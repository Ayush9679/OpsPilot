
import argparse
import hashlib
import json
import os

from contextlib import contextmanager
from getpass import getpass
from uuid import uuid4

import psycopg

from psycopg.rows import dict_row
from langgraph.types import Command

from .auth import (
    authenticate,
    get_principal,
    require_permission,
    AuthorizationError,
    auth_connection,
    PERMISSIONS
)

from ..agents.tool_agent.checkpointing import (
    open_checkpointer,
    create_persistent_agent,
    graph_config,
    pending_approvals
)


@contextmanager
def approval_connection():

    with psycopg.connect(
        os.environ["CHECKPOINT_DATABASE_URL"],
        row_factory=dict_row,
        connect_timeout=10
    ) as conn:

        identity = conn.execute(
            "SELECT current_user AS role"
        ).fetchone()

        if identity["role"] != "opspilot_checkpoint":
            raise RuntimeError(
                "Unexpected approval database role"
            )

        yield conn


# ==========================================
# Approval database setup
# ==========================================

def setup_approvals():

    with approval_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS
            opspilot_checkpoints.approval_requests (

                thread_id TEXT PRIMARY KEY,

                organization_id TEXT NOT NULL,

                requester_id TEXT NOT NULL,

                approver_id TEXT,

                fingerprint TEXT NOT NULL,

                status TEXT NOT NULL DEFAULT 'pending'

                    CHECK (status IN (
                        'pending',
                        'claimed',
                        'executing',
                        'rejected',
                        'completed',
                        'uncertain'
                    )),

                created_at TIMESTAMPTZ
                    NOT NULL DEFAULT NOW(),

                expires_at TIMESTAMPTZ
                    NOT NULL DEFAULT (
                        NOW() + INTERVAL '15 minutes'
                    ),

                decided_at TIMESTAMPTZ,

                executed_at TIMESTAMPTZ
            )
        """)

    print("PASS: Durable approval table initialized")


# ==========================================
# Exact action fingerprinting
# ==========================================

def proposal(state):

    name = state["tool_name"]

    return {
        "tool_name": name,
        "arguments": state["arguments"],
        "policy": state["policy"],
        "schema": state["registry"][name]["input_schema"]
    }


def fingerprint(payload):

    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()


def get_pending_proposal(agent, config):

    snapshot = agent.get_state(config)

    pending = pending_approvals(snapshot)

    if (
        len(pending) != 1
        or snapshot.values.get("status")
            != "awaiting_approval"
    ):

        raise AuthorizationError(
            "No valid pending approval"
        )

    payload = proposal(snapshot.values)

    if payload["policy"] != "local_write":

        raise AuthorizationError(
            "Unsupported approval policy"
        )

    for key in [
        "tool_name", "arguments", "policy"
    ]:

        if pending[0].get(key) != payload[key]:

            raise AuthorizationError(
                "Approval payload mismatch"
            )

    return payload


def public_result(result):

    return {
        "status": result.get("status"),
        "answer": result.get("answer"),
        "tool_name": result.get("tool_name"),
        "result": result.get("result")
    }


# ==========================================
# Start authenticated workflow
# ==========================================

def start_request(token, question, llm=None):

    principal = get_principal(token)

    require_permission(principal, "tool:use")

    if (
        not isinstance(question, str)
        or not question.strip()
        or len(question) > 4000
    ):
        raise ValueError("Invalid request")

    thread_id = uuid4().hex

    config = graph_config(thread_id)

    with open_checkpointer() as saver:

        agent = create_persistent_agent(
            saver,
            llm=llm
        )

        result = agent.invoke(
            {
                "question": question,
                "status": "started",
                "approved": False
            },
            config=config
        )

        if not result.get("__interrupt__"):

            return {
                "thread_id": thread_id,
                **public_result(result)
            }

        payload = get_pending_proposal(
            agent,
            config
        )

    digest = fingerprint(payload)

    with approval_connection() as conn:

        conn.execute("""
            INSERT INTO
                opspilot_checkpoints.approval_requests
            (
                thread_id,
                organization_id,
                requester_id,
                fingerprint
            )
            VALUES (%s, %s, %s, %s)
        """, (
            thread_id,
            principal.organization_id,
            principal.user_id,
            digest
        ))

    return {
        "thread_id": thread_id,
        "status": "awaiting_approval",
        "fingerprint": digest,
        "proposal": payload
    }


# ==========================================
# Authorized approval lookup
# ==========================================

def load_approval(principal, thread_id):

    if (
        not isinstance(thread_id, str)
        or not thread_id
        or len(thread_id) > 128
    ):
        raise AuthorizationError("Invalid thread")

    with approval_connection() as conn:

        row = conn.execute("""
            SELECT *,
                expires_at <= clock_timestamp()
                    AS expired

            FROM
                opspilot_checkpoints.approval_requests

            WHERE thread_id = %s

              AND organization_id = %s
        """, (
            thread_id,
            principal.organization_id
        )).fetchone()

    if not row:

        raise AuthorizationError(
            "Approval access denied"
        )

    if (
        principal.user_id != row["requester_id"]
        and principal.role != "admin"
    ):

        raise AuthorizationError(
            "Approval access denied"
        )

    return row


def inspect_request(token, thread_id):

    principal = get_principal(token)

    row = load_approval(
        principal,
        thread_id
    )

    response = {
        "thread_id": thread_id,
        "status": row["status"],
        "expired": row["expired"],
        "expires_at": row["expires_at"],
        "fingerprint": row["fingerprint"]
    }

    if (
        row["status"] == "pending"
        and not row["expired"]
    ):

        with open_checkpointer() as saver:

            agent = create_persistent_agent(saver)

            payload = get_pending_proposal(
                agent,
                graph_config(thread_id)
            )

        if fingerprint(payload) != row["fingerprint"]:

            raise AuthorizationError(
                "Approval integrity check failed"
            )

        response["proposal"] = payload

    return response


# ==========================================
# Atomic decision
# ==========================================

def claim_decision(
    principal,
    thread_id,
    digest,
    approved
):

    require_permission(
        principal,
        "approval:decide"
    )

    if type(approved) is not bool:

        raise ValueError("Invalid approval decision")

    new_status = (
        "claimed" if approved else "rejected"
    )

    with approval_connection() as conn:

        row = conn.execute("""
            UPDATE
                opspilot_checkpoints.approval_requests

            SET status = %s,
                approver_id = %s,
                decided_at = clock_timestamp()

            WHERE thread_id = %s

              AND organization_id = %s

              AND fingerprint = %s

              AND status = 'pending'

              AND expires_at > clock_timestamp()

            RETURNING thread_id

        """, (
            new_status,
            principal.user_id,
            thread_id,
            principal.organization_id,
            digest
        )).fetchone()

        if not row:

            raise AuthorizationError(
                "Approval expired, changed or already used"
            )


# ==========================================
# Consume one-time execution authorization
# ==========================================

def consume_approval(
    token,
    thread_id,
    state
):

    principal = get_principal(token)

    require_permission(
        principal,
        "approval:decide"
    )

    digest = fingerprint(proposal(state))

    row = load_approval(
        principal,
        thread_id
    )

    # Verify that the original requester
    # still has permission to use tools.

    with auth_connection() as conn:

        requester = conn.execute("""
            SELECT m.role

            FROM opspilot_security.memberships m

            JOIN opspilot_security.users u
                ON u.user_id = m.user_id

            WHERE m.organization_id = %s

              AND m.user_id = %s

              AND m.active = TRUE

              AND u.active = TRUE
        """, (
            principal.organization_id,
            row["requester_id"]
        )).fetchone()

    if (
        not requester
        or "tool:use" not in PERMISSIONS.get(
            requester["role"], frozenset()
        )
    ):

        raise AuthorizationError(
            "Requester permission revoked"
        )

    with approval_connection() as conn:

        consumed = conn.execute("""
            UPDATE
                opspilot_checkpoints.approval_requests

            SET status = 'executing',
                executed_at = clock_timestamp()

            WHERE thread_id = %s

              AND organization_id = %s

              AND approver_id = %s

              AND fingerprint = %s

              AND status = 'claimed'

              AND expires_at > clock_timestamp()

            RETURNING thread_id

        """, (
            thread_id,
            principal.organization_id,
            principal.user_id,
            digest
        )).fetchone()

        if not consumed:

            raise AuthorizationError(
                "Execution authorization unavailable"
            )


# ==========================================
# Record execution outcome
# ==========================================

def finish_execution(
    principal,
    thread_id,
    successful
):

    with approval_connection() as conn:

        conn.execute("""
            UPDATE
                opspilot_checkpoints.approval_requests

            SET status = CASE

                WHEN %s AND status = 'executing'
                    THEN 'completed'

                ELSE 'uncertain'

            END

            WHERE thread_id = %s

              AND organization_id = %s

              AND approver_id = %s

              AND status IN ('claimed', 'executing')

        """, (
            successful,
            thread_id,
            principal.organization_id,
            principal.user_id
        ))


# ==========================================
# Authenticated approve/reject workflow
# ==========================================

def decide_request(
    token,
    thread_id,
    expected_fingerprint,
    approved
):

    principal = get_principal(token)

    require_permission(
        principal,
        "approval:decide"
    )

    if type(approved) is not bool:

        raise ValueError("Invalid decision")

    row = load_approval(
        principal,
        thread_id
    )

    if (
        row["status"] != "pending"
        or row["expired"]
        or row["fingerprint"] != expected_fingerprint
    ):

        raise AuthorizationError(
            "Approval unavailable or changed"
        )

    config = graph_config(thread_id)

    def guard(state):

        consume_approval(
            token,
            thread_id,
            state
        )

    with open_checkpointer() as saver:

        agent = create_persistent_agent(
            saver,
            approval_guard=guard
        )

        payload = get_pending_proposal(
            agent,
            config
        )

        if (
            fingerprint(payload)
            != expected_fingerprint
        ):

            raise AuthorizationError(
                "Tool proposal has changed"
            )

        claim_decision(
            principal,
            thread_id,
            expected_fingerprint,
            approved
        )

        try:

            result = agent.invoke(
                Command(resume=approved),
                config=config
            )

        except Exception:

            if approved:

                finish_execution(
                    principal,
                    thread_id,
                    False
                )

            raise

        if approved:

            finish_execution(
                principal,
                thread_id,
                result.get("status") == "success"
            )

        return public_result(result)


# ==========================================
# Local authenticated CLI
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "command",
        choices=["setup", "start", "inspect", "decide"]
    )

    parser.add_argument("--thread-id")

    args = parser.parse_args()

    if args.command == "setup":

        setup_approvals()

        return

    if (
        args.command != "start"
        and not args.thread_id
    ):
        parser.error("--thread-id is required")

    token = authenticate(
        email=input("Email: ").strip(),
        password=getpass("Password: "),
        organization=input("Organization: ").strip()
    )

    if args.command == "start":

        result = start_request(
            token,
            input("Ask OpsPilot: ")
        )

    elif args.command == "inspect":

        result = inspect_request(
            token,
            args.thread_id
        )

    else:

        preview = inspect_request(
            token,
            args.thread_id
        )

        print(json.dumps(
            preview,
            indent=2,
            default=str
        ))

        decision = input(
            "Type APPROVE or REJECT: "
        ).strip()

        if decision not in {"APPROVE", "REJECT"}:

            raise ValueError(
                "No valid decision supplied"
            )

        result = decide_request(
            token,
            args.thread_id,
            preview["fingerprint"],
            decision == "APPROVE"
        )

    print(json.dumps(
        result,
        indent=2,
        default=str,
        ensure_ascii=True
    ))


if __name__ == "__main__":

    main()
