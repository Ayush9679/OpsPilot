
from datetime import datetime, timezone


def prepare_report(
    title: str,
    summary: str,
    sections: list[dict[str, str]]
) -> dict:

    title = title.strip()
    summary = summary.strip()

    if not title or len(title) > 200:
        raise ValueError("Invalid report title")

    if not summary or len(summary) > 10000:
        raise ValueError("Invalid report summary")

    if not 1 <= len(sections) <= 20:
        raise ValueError("Invalid number of sections")

    normalized_sections = []

    for section in sections:

        if set(section) != {"heading", "content"}:
            raise ValueError("Invalid section structure")

        heading = section["heading"].strip()
        content = section["content"].strip()

        if not heading or len(heading) > 200:
            raise ValueError("Invalid section heading")

        if not content or len(content) > 10000:
            raise ValueError("Invalid section content")

        normalized_sections.append({
            "heading": heading,
            "content": content
        })

    return {
        "type": "business_report",
        "title": title,
        "summary": summary,
        "sections": normalized_sections,
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "prepared",
        "exported": False
    }
