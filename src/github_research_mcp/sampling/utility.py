"""Sampling utilities for the GitHub Research MCP server.

This module provides helper functions for working with FastMCP's sampling API.
Most sampling functionality is now handled by FastMCP's ctx.sample() method.
"""

from typing import Literal

from mcp.types import (
    SamplingMessage,
    TextContent,
)


def new_sampling_message(role: Literal["user", "assistant"], content: str | list[str]) -> SamplingMessage:
    """Create a SamplingMessage with text content.

    Args:
        role: The role of the message ("user" or "assistant").
        content: The text content, either as a string or list of strings (joined with newlines).

    Returns:
        A SamplingMessage with the specified role and text content.
    """
    if isinstance(content, list):
        content = "\n".join(content)

    return SamplingMessage(role=role, content=TextContent(type="text", text=content))


def new_assistant_sampling_message(content: str | list[str]) -> SamplingMessage:
    """Create an assistant SamplingMessage with text content.

    Args:
        content: The text content, either as a string or list of strings.

    Returns:
        A SamplingMessage with role="assistant" and the specified text content.
    """
    return new_sampling_message("assistant", content)


def new_user_sampling_message(content: str | list[str]) -> SamplingMessage:
    """Create a user SamplingMessage with text content.

    Args:
        content: The text content, either as a string or list of strings.

    Returns:
        A SamplingMessage with role="user" and the specified text content.
    """
    return new_sampling_message("user", content)
