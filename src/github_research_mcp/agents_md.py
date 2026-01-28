"""The entrypoint for the publicly hosted Agents.md Generator MCP Server."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import click
from fastmcp.server.middleware.caching import ResponseCachingMiddleware
from fastmcp.server.middleware.logging import LoggingMiddleware
from fastmcp.server.server import FastMCP
from fastmcp.tools import Tool
from fastmcp.utilities.logging import configure_logging, get_logger

from github_research_mcp.clients.cache import get_cache_backend
from github_research_mcp.clients.github import GitHubResearchClient
from github_research_mcp.sampling.handler import get_sampling_handler
from github_research_mcp.servers.code import CodeServer
from github_research_mcp.servers.contributing import ContributingGuidelines, ContributingServer
from github_research_mcp.servers.research import ResearchServer
from github_research_mcp.servers.summary import AgentsMdServer, RepositorySummary
from github_research_mcp.utilities.stars import check_minimum_stars, check_owner_allowlist, get_minimum_stars

if TYPE_CHECKING:
    from logging import Logger

    from key_value.aio.protocols.key_value import AsyncKeyValue

logger: Logger = get_logger(__name__)

configure_logging()


def new_mcp_server():
    clone_dir: Path = Path(os.getenv("CLONE_DIR", "tmp"))
    if not clone_dir.exists():
        clone_dir.mkdir(parents=True, exist_ok=True)

    # Create shared infrastructure
    research_server: ResearchServer = ResearchServer(research_client=GitHubResearchClient())
    code_server: CodeServer = CodeServer(clone_dir=clone_dir)

    # Create specialized servers
    agents_md_server: AgentsMdServer = AgentsMdServer(research_server=research_server, code_server=code_server)
    contributing_server: ContributingServer = ContributingServer(research_server=research_server, code_server=code_server)

    async def _check_eligibility(owner: str, repo: str) -> None:
        """Check if repository meets eligibility requirements."""
        if not await check_minimum_stars(
            research_client=research_server.research_client, owner=owner, repo=repo
        ) and not check_owner_allowlist(owner=owner):
            msg = (
                f"Repository {owner}/{repo} is not eligible for generation, "
                f"it has less than {get_minimum_stars()} stars and is not explicitly allowlisted."
            )
            raise ValueError(msg)

    async def generate_agents_md(owner: str, repo: str) -> RepositorySummary:
        """Generate an AGENTS.md summary for a GitHub repository.

        Analyzes repository structure, documentation, and code to create a machine-actionable
        instruction set for AI coding agents.
        """
        await _check_eligibility(owner=owner, repo=repo)
        return await agents_md_server.summarize_repository(owner=owner, repo=repo)

    async def generate_contributing_md(owner: str, repo: str) -> ContributingGuidelines:
        """Generate CONTRIBUTING.md guidelines for a GitHub repository.

        Analyzes recent merged PRs, review patterns, CI/CD configuration, and existing
        documentation to create contribution guidelines that help AI agents submit
        successful pull requests.
        """
        await _check_eligibility(owner=owner, repo=repo)
        return await contributing_server.generate_contributing_guidelines(owner=owner, repo=repo)

    key_value_store: AsyncKeyValue = get_cache_backend()
    response_caching_middleware: ResponseCachingMiddleware = ResponseCachingMiddleware(cache_storage=key_value_store)
    logging_middleware: LoggingMiddleware = LoggingMiddleware(include_payloads=True, logger=logger)

    return FastMCP[None](
        name="Agents.md Generator",
        sampling_handler=get_sampling_handler(),
        sampling_handler_behavior="always",
        tools=[
            Tool.from_function(fn=generate_agents_md),
            Tool.from_function(fn=generate_contributing_md),
        ],
        middleware=[logging_middleware, response_caching_middleware],
    )


mcp: FastMCP[None] = new_mcp_server()


@click.command()
@click.option(
    "--mcp-transport", type=click.Choice(["stdio", "streamable-http"]), default="stdio", help="The transport to run the MCP server on"
)
def run_mcp(mcp_transport: Literal["stdio", "streamable-http"]):
    mcp.run(transport=mcp_transport)


if __name__ == "__main__":
    run_mcp()
