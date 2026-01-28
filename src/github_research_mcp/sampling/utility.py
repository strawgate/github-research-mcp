"""Sampling utilities for the GitHub Research MCP server.

This module provides helper functions for working with FastMCP's sampling API.
Most sampling functionality is now handled by FastMCP's ctx.sample() method.
"""

import inspect
from logging import Logger
from typing import Any

from fastmcp.server.sampling import SamplingTool
from fastmcp.tools.function_tool import FunctionTool
from fastmcp.tools.tool_transform import TransformedTool


def sampling_tool_from_tool(
    tool: FunctionTool | TransformedTool,
    logger: Logger | None = None,
) -> SamplingTool:
    """Convert a FunctionTool or TransformedTool to a SamplingTool.

    This allows using TransformedTool's argument hiding/defaulting capabilities
    with ctx.sample()'s tool calling.

    Args:
        tool: A FunctionTool (from Tool.from_function) or TransformedTool instance.
        logger: Optional logger to log tool invocations. If provided, logs each call.

    Returns:
        A SamplingTool that wraps the tool's function with its schema.
    """
    fn = tool.fn

    if logger is not None:
        original_fn = fn

        async def logging_wrapper(**kwargs: Any) -> Any:
            logger.info(f"Sampling tool '{tool.name}' called with args: {kwargs}")
            result = original_fn(**kwargs)
            if inspect.isawaitable(result):
                result = await result
            logger.info(f"Sampling tool '{tool.name}' completed")
            return result

        fn = logging_wrapper

    return SamplingTool(
        name=tool.name,
        description=tool.description,
        parameters=tool.parameters,
        fn=fn,
    )
