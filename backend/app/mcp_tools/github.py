
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[3]

load_dotenv(ROOT / ".env")


def get_github_config():

    token = os.getenv("GITHUB_TOKEN")
    owner = os.getenv("GITHUB_OWNER")
    repo = os.getenv("GITHUB_REPO")

    if not all([token, owner, repo]):
        raise RuntimeError(
            "GitHub configuration is missing"
        )

    if not all(
        re.fullmatch(r"[A-Za-z0-9_.-]+", value)
        and value not in {".", ".."}
        for value in (owner, repo)
    ):
        raise ValueError(
            "Invalid repository configuration"
        )

    return token, owner, repo


def list_github_issues(
    state: str = "open",
    limit: int = 10
) -> dict:

    if state not in {"open", "closed", "all"}:
        raise ValueError("Invalid issue state")

    if type(limit) is not int or not 1 <= limit <= 30:
        raise ValueError("Limit must be between 1 and 30")

    token, owner, repo = get_github_config()

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2026-03-10"
    }

    url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/issues"
    )

    try:

        with httpx.Client(
            timeout=15.0,
            follow_redirects=False
        ) as client:

            response = client.get(
                url,
                headers=headers,
                params={
                    "state": state,
                    "per_page": 100
                }
            )

    except httpx.RequestError:

        raise RuntimeError(
            "GitHub connection failed"
        ) from None

    if response.status_code != 200:

        raise RuntimeError(
            f"GitHub API returned HTTP "
            f"{response.status_code}"
        )

    issues = []

    for item in response.json():

        # Exclude pull requests.
        if "pull_request" in item:
            continue

        issues.append({
            "number": item["number"],
            "title": item["title"],
            "state": item["state"],
            "labels": [
                label["name"]
                for label in item.get("labels", [])
            ],
            "created_at": item["created_at"],
            "updated_at": item["updated_at"],
            "url": item["html_url"]
        })

    truncated = (
        len(issues) > limit
        or "next" in response.links
    )

    return {
        "repository": f"{owner}/{repo}",
        "state": state,
        "count": len(issues[:limit]),
        "issues": issues[:limit],
        "truncated": truncated
    }
