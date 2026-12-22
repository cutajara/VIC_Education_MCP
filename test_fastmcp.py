import asyncio

from fastmcp import Client

from server import mcp


def test_fastmcp_server_registers_and_calls_tool():
    async def exercise_client():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            assert "list_learning_areas" in {tool.name for tool in tools}

            result = await client.call_tool(
                "list_learning_areas", {"learning_area": "Maths"}
            )
            assert not result.is_error
            assert result.data["learning_areas"][0]["name"] == "Mathematics"

    asyncio.run(exercise_client())
