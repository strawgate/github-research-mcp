"""Tests for sampling utility functions and FastMCP 3.0 ctx.sample() integration."""

from collections.abc import AsyncGenerator
from typing import Any

import pytest
from fastmcp import Client, Context, FastMCP
from fastmcp.server.context import SamplingResult
from fastmcp.server.sampling import SamplingTool
from inline_snapshot import snapshot
from mcp.types import SamplingMessage, TextContent
from pydantic import BaseModel, Field


class TrackingServer:
    """Helper class to track tool calls during tests."""

    calls: list[tuple[str, dict[str, Any]]]

    def __init__(self):
        self.calls = []

    def add_call(self, name: str, arguments: dict[str, Any]):
        self.calls.append((name, arguments))

    def get_calls(self) -> list[tuple[str, dict[str, Any]]]:
        return self.calls

    def get_call_count(self) -> int:
        return len(self.calls)


@pytest.fixture
async def tracking_server() -> TrackingServer:
    return TrackingServer()


@pytest.fixture
async def tool_server(tracking_server: TrackingServer) -> FastMCP[Any]:
    fastmcp = FastMCP[Any](name="Test Server")

    @fastmcp.tool
    async def test_tool(arg1: str, arg2: int) -> str:  # pyright: ignore[reportUnusedFunction]
        tracking_server.add_call("test_tool", {"arg1": arg1, "arg2": arg2})
        return f"Hello, world! {arg1} {arg2}"

    @fastmcp.tool
    async def test_tool2(arg1: str, arg2: int) -> str:  # pyright: ignore[reportUnusedFunction]
        tracking_server.add_call("test_tool2", {"arg1": arg1, "arg2": arg2})
        return f"Hello, world! {arg1} {arg2}"

    return fastmcp


class AMadeUpPerson(BaseModel):
    """A test model for structured sampling output."""

    name: str = Field(description="The name of a made up person.")
    age: int = Field(description="The age of a made up person.")


async def test_native_structured_sample(sampling_handler, tool_server: FastMCP[Any]):
    """Test that ctx.sample() with result_type produces structured output."""
    _ = tool_server  # Fixture required but value not used
    server = FastMCP[Any](
        name="Test Server",
        sampling_handler=sampling_handler,
    )

    sampling_result: SamplingResult[AMadeUpPerson] | None = None

    @server.tool
    async def test_native_structured_sampling(context: Context) -> None:  # pyright: ignore[reportUnusedFunction]
        nonlocal sampling_result
        sampling_result = await context.sample(
            system_prompt="You are a helpful assistant.",
            messages=[
                SamplingMessage(role="user", content=TextContent(type="text", text="Return a person object with name John and age 30."))
            ],
            result_type=AMadeUpPerson,
        )

    async with Client[Any](transport=server) as client:
        _ = await client.call_tool(name="test_native_structured_sampling")

    assert sampling_result is not None
    result: AMadeUpPerson = sampling_result.result  # pyright: ignore[reportUnreachable]
    assert result is not None
    assert result.name == "John"
    assert result.age == 30


class TestNativeToolCalling:
    """Tests for FastMCP 3.0 ctx.sample() with tool calling."""

    @pytest.fixture
    async def sampling_server(self, sampling_handler, tool_server: FastMCP[Any]) -> FastMCP[Any]:
        server = FastMCP[Any](
            name="Test Server",
            sampling_handler=sampling_handler,
        )
        server.mount(server=tool_server)
        return server

    @pytest.fixture
    async def sampling_server_client(self, sampling_server: FastMCP[Any]) -> AsyncGenerator[Client[Any], None]:
        async with Client[Any](transport=sampling_server) as client:
            yield client

    async def test_structured_sample(self, sampling_server: FastMCP[Any], sampling_server_client: Client[Any]):
        """Test structured output via ctx.sample() with result_type."""

        @sampling_server.tool
        async def test_structured_sample(context: Context) -> AMadeUpPerson:  # pyright: ignore[reportUnusedFunction]
            result: SamplingResult[AMadeUpPerson] = await context.sample(
                system_prompt="You are a helpful assistant.",
                messages=[
                    SamplingMessage(role="user", content=TextContent(type="text", text="Return a person object with name John and age 30."))
                ],
                result_type=AMadeUpPerson,
            )
            return result.result

        call_tool_result = await sampling_server_client.call_tool(name="test_structured_sample")
        assert call_tool_result.structured_content == snapshot({"name": "John", "age": 30})

    async def test_fn_call(self, sampling_server: FastMCP[Any], sampling_server_client: Client[Any]):
        """Test that a function can be called as a tool during ctx.sample()."""
        tool_one_calls = 0

        async def test_tool_one() -> None:
            nonlocal tool_one_calls
            tool_one_calls += 1

        @sampling_server.tool
        async def test_tool_calls(context: Context) -> SamplingResult[str]:  # pyright: ignore[reportUnusedFunction]
            result: SamplingResult[str] = await context.sample(
                system_prompt="You are a helpful assistant.",
                tools=[test_tool_one],
                messages=["call all available tools please"],
            )
            return result

        _ = await sampling_server_client.call_tool(name="test_tool_calls")
        assert tool_one_calls == 1

    async def test_sampling_tool_call(self, sampling_server: FastMCP[Any], sampling_server_client: Client[Any]):
        """Test that SamplingTool objects can be used with ctx.sample()."""
        tool_one_calls = 0

        async def test_tool_one_fn() -> str:
            nonlocal tool_one_calls
            tool_one_calls += 1
            return "Tool one called!"

        # Create a SamplingTool directly
        sampling_tool = SamplingTool.from_function(test_tool_one_fn, name="test_tool_one")

        @sampling_server.tool
        async def test_tool_calls(context: Context) -> SamplingResult[str]:  # pyright: ignore[reportUnusedFunction]
            result: SamplingResult[str] = await context.sample(
                system_prompt="You are a helpful assistant.",
                tools=[sampling_tool],
                messages=["call all available tools please"],
            )
            return result

        _ = await sampling_server_client.call_tool(name="test_tool_calls")
        assert tool_one_calls == 1


async def test_native_tool_calling_with_structured_output(sampling_handler, tool_server: FastMCP[Any], tracking_server: TrackingServer):
    """Test that ctx.sample() can use tools AND produce structured output."""
    _ = tool_server  # Fixture required but value not used
    server = FastMCP[Any](
        name="Test Server",
        sampling_handler=sampling_handler,
    )

    sampling_result: SamplingResult[AMadeUpPerson] | None = None

    # Create tools directly from functions with bound tracking
    async def tracked_test_tool(arg1: str, arg2: int) -> str:
        tracking_server.add_call("test_tool", {"arg1": arg1, "arg2": arg2})
        return f"Result: {arg1} is {arg2} years old"

    async def tracked_test_tool2(arg1: str, arg2: int) -> str:
        tracking_server.add_call("test_tool2", {"arg1": arg1, "arg2": arg2})
        return f"Verified: {arg1}, age {arg2}"

    sampling_tools = [
        SamplingTool.from_function(tracked_test_tool, name="test_tool"),
        SamplingTool.from_function(tracked_test_tool2, name="test_tool2"),
    ]

    @server.tool
    async def test_native_tool_calling_sample(context: Context) -> None:  # pyright: ignore[reportUnusedFunction]
        nonlocal sampling_result
        sampling_result = await context.sample(
            system_prompt="You are a helpful assistant.",
            messages=[
                SamplingMessage(role="user", content=TextContent(type="text", text="Return a person object with name John and age 30."))
            ],
            tools=sampling_tools,
            result_type=AMadeUpPerson,
        )

    async with Client[Any](transport=server) as client:
        _ = await client.call_tool(name="test_native_tool_calling_sample")

    assert sampling_result is not None
    result: AMadeUpPerson = sampling_result.result  # pyright: ignore[reportUnreachable]
    assert result is not None
    assert result.name == "John"
    assert result.age == 30

    # Note: Tools may or may not be called depending on the model's decision
    # The important thing is that structured output works
