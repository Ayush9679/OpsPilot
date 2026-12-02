
import math

from mcp.server.fastmcp import FastMCP
from .github import list_github_issues
from .email_adapter import prepare_email
from .report_adapter import prepare_report
from .pdf_adapter import generate_pdf_report
from pydantic import BaseModel, ConfigDict, Field

mcp = FastMCP("OpsPilot-Tools")
class ReportSection(BaseModel):

    model_config = ConfigDict(extra="forbid")

    heading: str = Field(
        min_length=1,
        max_length=200,
        description="Title of the report section"
    )

    content: str = Field(
        min_length=1,
        max_length=10000,
        description="Detailed content of the section"
    )


@mcp.tool()
def get_service_status() -> dict:
    """Check whether the OpsPilot MCP tool server is available."""

    return {
        "service": "OpsPilot-Tools",
        "status": "healthy"
    }


@mcp.tool()
def calculate_percentage_change(
    previous_value: float,
    current_value: float
) -> dict:
    """
    Calculate percentage change between two numeric values.
    Useful for comparing revenue, expenses and other metrics.
    """

    if not all(
        math.isfinite(value)
        for value in (previous_value, current_value)
    ):
        raise ValueError("Values must be finite")

    if previous_value == 0:
        raise ValueError(
            "Previous value cannot be zero"
        )

    change = (
        (current_value - previous_value)
        / previous_value
    ) * 100

    if not math.isfinite(change):
        raise ValueError("Result exceeds numeric limits")

    return {
        "previous_value": previous_value,
        "current_value": current_value,
        "percentage_change": round(change, 2),
        "direction": (
            "increase" if change > 0
            else "decrease" if change < 0
            else "unchanged"
        )
    }


@mcp.tool()
def github_list_issues(
    state: str = "open",
    limit: int = 10
) -> dict:
    """
    Retrieve GitHub issues from the authorized repository.
    Supports open, closed and all issue states.
    This is a read-only operation.
    """

    return list_github_issues(
        state=state,
        limit=limit
    )


@mcp.tool()
def draft_email(
    recipient: str,
    subject: str,
    body: str
) -> dict:
    """
    Prepare a professional email draft.
    Does not send email.
    Sending requires separate human approval.
    """

    return prepare_email(
        recipient=recipient,
        subject=subject,
        body=body
    )



@mcp.tool()
def draft_business_report(
    title: str,
    summary: str,
    sections: list[ReportSection]
) -> dict:
    """
    Prepare a structured business report.

    Every section must contain exactly two fields:
    heading and content.

    Does not invent or retrieve business data.
    """

    return prepare_report(
        title=title,
        summary=summary,
        sections=[
            section.model_dump()
            for section in sections
        ]
    )



@mcp.tool()
def export_pdf_report(
    title: str,
    summary: str,
    sections: list[ReportSection]
) -> dict:
    """
    Generate a PDF report from supplied findings.

    Every section must contain exactly two fields:
    heading and content.

    Saves the report locally.
    Does not send or publish the report.
    """

    return generate_pdf_report(
        title=title,
        summary=summary,
        sections=[
            section.model_dump()
            for section in sections
        ]
    )



if __name__ == "__main__":
    mcp.run(transport="stdio")
