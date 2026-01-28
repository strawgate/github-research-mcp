"""Summary server for generating repository summaries using FastMCP 3.0 sampling."""

import asyncio
from collections.abc import Sequence
from logging import Logger
from typing import TYPE_CHECKING, Any

import yaml
from fastmcp.server.dependencies import get_context
from fastmcp.server.sampling import SamplingResult, SamplingTool
from fastmcp.server.server import FastMCP
from fastmcp.tools import Tool
from fastmcp.tools.tool_transform import ArgTransform, TransformedTool
from fastmcp.utilities.logging import get_logger
from mcp.types import ModelHint, ModelPreferences
from pydantic import BaseModel, Field

from github_research_mcp.clients.models.github import Repository, RepositoryFileWithContent
from github_research_mcp.models.repository.tree import (
    PrunedRepositoryTree,
    RepositoryFileCountEntry,
    RepositoryTree,
)
from github_research_mcp.sampling.utility import sampling_tool_from_tool
from github_research_mcp.servers.code import CodeServer
from github_research_mcp.servers.prompts.summarize_repository import OUTPUT_FORMAT, SUMMARIZE_SYSTEM_PROMPT
from github_research_mcp.servers.research import (
    DEFAULT_TRUNCATE_README_CHARACTERS,
    DEFAULT_TRUNCATE_README_LINES,
    ResearchServer,
)
from github_research_mcp.servers.shared.annotations import OWNER, REPO

if TYPE_CHECKING:
    from types import CoroutineType

    from fastmcp.server.context import Context

SUMMARY_REPOSITORY_TREE_DEPTH = 4
SUMMARY_EXTENSION_STATISTICS_TOP_N = 20


class RepositorySummary(BaseModel):
    """A summary of a repository - used as the structured output type for ctx.sample()."""

    name: str = Field(description="The name of the repository.")
    full_name: str = Field(description="The full name of the repository (owner/repo).")
    description: str | None = Field(default=None, description="The repository description.")
    summary: str = Field(description="The generated AGENTS.md summary of the repository.")


def dump_model_as_yaml(model: BaseModel | Sequence[BaseModel], /) -> str:
    """Dump a Pydantic model or sequence of models as YAML."""
    if isinstance(model, BaseModel):
        return yaml.safe_dump(model.model_dump(), sort_keys=False, indent=1, width=400)

    return "\n".join([yaml.safe_dump(item.model_dump(), sort_keys=False, indent=1, width=400) for item in model])


class AgentsMdServer:
    """A Research Server that provides additional tools for summarization.

    Uses FastMCP 3.0's ctx.sample() with tools for agentic repository exploration
    and structured output for generating AGENTS.md summaries.
    """

    def __init__(self, research_server: ResearchServer, code_server: CodeServer, logger: Logger | None = None):
        self.logger: Logger = logger or get_logger(name=__name__)
        self.research_server: ResearchServer = research_server
        self.code_server: CodeServer = code_server

    def register_tools(self, fastmcp: FastMCP[Any]) -> FastMCP[Any]:
        """Register the summarize_repository tool with the FastMCP instance."""
        _ = fastmcp.add_tool(tool=Tool.from_function(fn=self.summarize_repository))
        return fastmcp

    async def _get_info_for_summary(self, repository: Repository, owner: OWNER, repo: REPO) -> str:
        """Gather initial repository information for the summary prompt."""
        tasks: tuple[
            CoroutineType[Any, Any, list[RepositoryFileWithContent]],
            CoroutineType[Any, Any, RepositoryTree],
            CoroutineType[Any, Any, list[RepositoryFileCountEntry]],
        ] = (
            self.research_server.get_readmes(owner=owner, repo=repo),
            self.research_server.research_client.get_repository_tree(owner=owner, repo=repo),
            self.research_server.get_file_extension_statistics(owner=owner, repo=repo, top_n=SUMMARY_EXTENSION_STATISTICS_TOP_N),
        )

        readmes, repository_tree, file_extension_statistics = await asyncio.gather(*tasks)

        user_prompt: str = f"""# Repository Information
The following is the information about the repository:

## Metadata
{dump_model_as_yaml(repository)}

## Repository Readmes
The first {DEFAULT_TRUNCATE_README_LINES} lines / {DEFAULT_TRUNCATE_README_CHARACTERS} characters of the
following readmes were gathered for your summary:
{dump_model_as_yaml(readmes)}

## Repository Most Common File Extensions
The following are the {SUMMARY_EXTENSION_STATISTICS_TOP_N} most common file extensions in the repository:
{dump_model_as_yaml(file_extension_statistics)}

## Repository Layout
The following are the files available in the root of the repository:
{repository_tree.files}

The following is first {SUMMARY_REPOSITORY_TREE_DEPTH} levels deep of the repository:
{dump_model_as_yaml(PrunedRepositoryTree.from_repository_tree(repository_tree, depth=SUMMARY_REPOSITORY_TREE_DEPTH).directories)}
"""

        return user_prompt

    def _get_sampling_tools(self, owner: OWNER, repo: REPO) -> list[SamplingTool]:
        """Create SamplingTools for the code server with owner/repo bound.

        Uses TransformedTool to hide owner/repo args and set their defaults,
        reusing existing tested CodeServer methods.
        """
        hide_owner_repo = {
            "owner": ArgTransform(hide=True, default=owner),
            "repo": ArgTransform(hide=True, default=repo),
        }

        transformed_tools = [
            TransformedTool.from_tool(
                tool=Tool.from_function(fn=self.code_server.get_file),
                transform_args=hide_owner_repo,
            ),
            TransformedTool.from_tool(
                tool=Tool.from_function(fn=self.code_server.get_files),
                transform_args=hide_owner_repo,
            ),
            TransformedTool.from_tool(
                tool=Tool.from_function(fn=self.code_server.find_files),
                transform_args=hide_owner_repo,
            ),
            TransformedTool.from_tool(
                tool=Tool.from_function(fn=self.code_server.search_code),
                transform_args=hide_owner_repo,
            ),
        ]

        return [sampling_tool_from_tool(t, logger=self.logger) for t in transformed_tools]

    async def summarize_repository(self, owner: OWNER, repo: REPO) -> RepositorySummary:
        """Generate an AGENTS.md summary for a repository.

        This tool uses FastMCP 3.0's ctx.sample() with tool calling to research
        and summarize a GitHub repository into a machine-actionable instruction set.
        """
        # Get the context for sampling
        ctx: Context = get_context()

        # Get repository metadata
        repository: Repository = await self.research_server.research_client.get_repository(owner=owner, repo=repo)

        # Get initial information for the prompt
        initial_user_prompt = await self._get_info_for_summary(repository=repository, owner=owner, repo=repo)

        # Get the sampling tools with owner/repo bound
        tools = self._get_sampling_tools(owner=owner, repo=repo)

        # Create the full prompt with instructions
        full_prompt = f"""{initial_user_prompt}

# Your Task

You have access to tools to explore the repository:
- `get_file` / `get_files`: Retrieve file contents by path
- `find_files`: Find files by glob patterns and types
- `search_code`: Search for code patterns using regex

Use these tools to gather the information you need to create a comprehensive AGENTS.md summary.
Focus on:
1. Build/test/lint commands and configuration
2. Architecture and key directories
3. Code style and conventions
4. Dependencies and compatibility requirements

**CRITICAL**: When you have gathered enough information, you MUST call the `final_response` tool
to provide your output. Do NOT return a text response - you must ALWAYS use the `final_response`
tool to submit the RepositorySummary with your generated AGENTS.md content.

{OUTPUT_FORMAT}
"""

        self.logger.info(f"Summarizing repository {owner}/{repo}. Starting sampling with tools.")

        # Use ctx.sample() with tools and structured output
        # FastMCP handles:
        # - Multi-turn tool calling loop (up to 100 iterations)
        # - Tool execution via SamplingTool.run()
        # - final_response tool for structured output
        # - Validation against RepositorySummary
        result: SamplingResult[RepositorySummary] = await ctx.sample(
            messages=full_prompt,
            system_prompt=SUMMARIZE_SYSTEM_PROMPT,
            tools=tools,
            result_type=RepositorySummary,
            max_tokens=10000,
            temperature=0.3,
            model_preferences=ModelPreferences(hints=[ModelHint(name="gemini-3-flash-preview")]),
        )

        self.logger.info(f"Summarizing repository {owner}/{repo}. Summary complete.")

        return result.result
