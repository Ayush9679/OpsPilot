
import asyncio
import json
import sys

from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parents[3]


SERVER_CONFIG = StdioServerParameters(
    command=sys.executable,
    args=[
        "-m",
        "backend.app.mcp_tools.server"
    ],
    cwd=str(ROOT)
)


async def discover_tools():

    async with stdio_client(
        SERVER_CONFIG
    ) as (read, write):

        async with ClientSession(
            read, write
        ) as session:

            await session.initialize()

            response = await session.list_tools()

            return [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.inputSchema
                }
                for tool in response.tools
            ]


async def main():

    tools = await discover_tools()

    print("\nDiscovered MCP tools:")

    print(json.dumps(
        tools,
        indent=2,
        ensure_ascii=False
    ))

    print(f"\nTotal tools discovered: {len(tools)}")

    assert len(tools) >= 2

    names = {tool["name"] for tool in tools}

    assert "get_service_status" in names

    assert "calculate_percentage_change" in names

    print("PASS: MCP server connection")
    print("PASS: Dynamic tool discovery")
    print("PASS: Tool argument schema discovery")



async def execute_validated_tool(
    tool_name,
    arguments,
    expected_schema,
    expected_policy,
    approved=False
):

    from .validator import (
        build_tool_registry,
        validate_tool_call,
        ToolValidationError
    )

    async with stdio_client(
        SERVER_CONFIG
    ) as (read, write):

        async with ClientSession(
            read, write
        ) as session:

            await session.initialize()

            # Refresh tool definitions using the same
            # session that will perform execution.

            response = await session.list_tools()

            discovered = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.inputSchema
                }
                for tool in response.tools
            ]

            registry = build_tool_registry(discovered)

            validated = validate_tool_call(
                tool_name,
                arguments,
                registry
            )

            policy = validated["policy"]

            if policy != expected_policy:

                raise ToolValidationError(
                    "Tool authorization has changed"
                )

            if (
                registry[tool_name]["input_schema"]
                != expected_schema
            ):

                raise ToolValidationError(
                    "Tool argument schema has changed"
                )

            # Fail closed for all other policies.

            if policy not in {
                "read_only",
                "computation",
                "draft_only",
                "local_write"
            }:

                raise ToolValidationError(
                    "Execution policy not supported"
                )

            if (
                policy == "local_write"
                and approved is not True
            ):

                raise ToolValidationError(
                    "Human approval required"
                )

            response = await session.call_tool(
                tool_name,
                arguments=validated["arguments"]
            )

            if response.isError:

                return {
                    "success": False,
                    "tool_name": tool_name,
                    "error": "MCP tool reported an error"
                }

            structured = getattr(
                response,
                "structuredContent",
                None
            )

            if structured is None:

                structured = response.model_dump(
                    mode="json"
                ).get("content", [])

            return {
                "success": True,
                "tool_name": tool_name,
                "result": structured
            }

if __name__ == "__main__":
    asyncio.run(main())
