from collections.abc import AsyncGenerator, Generator
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from fastmcp.client import Client, FastMCPTransport
from fastmcp.client.client import CallToolResult
from fastmcp.server import FastMCP
from inline_snapshot import snapshot

from github_research_mcp.clients.github import GitHubResearchClient
from github_research_mcp.servers.code import CodeServer
from github_research_mcp.servers.contributing import ContributingServer
from github_research_mcp.servers.research import ResearchServer
from tests.conftest import E2ERepository, dump_list_for_snapshot


def write_contributing_to_file(contributing: str, owner: str, repo: str):
    samples_dir = Path(__file__).parent.parent.parent / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    with Path(samples_dir / f"{owner}-{repo}-CONTRIBUTING.md").open("w") as f:
        _ = f.write(contributing)


def get_result_from_call_tool_result(call_tool_result: CallToolResult) -> dict[str, Any]:
    assert call_tool_result.structured_content is not None
    assert isinstance(call_tool_result.structured_content, dict)
    return call_tool_result.structured_content


def get_contributing_from_result(call_tool_result: CallToolResult) -> str:
    result = get_result_from_call_tool_result(call_tool_result=call_tool_result)

    contributing = result.get("contributing_md")
    assert contributing is not None
    return contributing  # pyright: ignore[reportAny]


@pytest.fixture
def code_server() -> Generator[CodeServer, Any, None]:
    with TemporaryDirectory() as temp_dir:
        code_server = CodeServer(clone_dir=Path(temp_dir))
        yield code_server


async def test_init(github_research_client: GitHubResearchClient, code_server: CodeServer) -> None:
    contributing_server = ContributingServer(
        research_server=ResearchServer(research_client=github_research_client),
        code_server=code_server,
    )
    assert contributing_server is not None


@pytest.fixture
def contributing_server(github_research_client: GitHubResearchClient, code_server: CodeServer) -> ContributingServer:
    return ContributingServer(
        research_server=ResearchServer(research_client=github_research_client),
        code_server=code_server,
    )


@pytest.fixture
def contributing_mcp(fastmcp: FastMCP, contributing_server: ContributingServer) -> FastMCP[Any]:
    return contributing_server.register_tools(fastmcp=fastmcp)


@pytest.fixture
async def contributing_mcp_client(contributing_mcp: FastMCP[Any]) -> AsyncGenerator[Client[FastMCPTransport], Any]:
    async with Client[FastMCPTransport](transport=contributing_mcp) as contributing_mcp_client:
        yield contributing_mcp_client


async def test_list_tools(contributing_mcp_client: Client[FastMCPTransport]) -> None:
    list_tools = await contributing_mcp_client.list_tools()
    assert dump_list_for_snapshot(list_tools, exclude_keys=["inputSchema", "outputSchema", "meta"]) == snapshot(
        [{"name": "generate_contributing_guidelines"}]
    )


async def test_generate_contributing_guidelines(contributing_mcp_client: Client[FastMCPTransport], e2e_repository: E2ERepository) -> None:
    call_tool_result: CallToolResult = await contributing_mcp_client.call_tool(
        "generate_contributing_guidelines",
        arguments={"owner": e2e_repository.owner, "repo": e2e_repository.repo},
    )

    contributing = get_contributing_from_result(call_tool_result=call_tool_result)
    assert contributing is not None
    assert len(contributing) > 200
    write_contributing_to_file(contributing=contributing, owner=e2e_repository.owner, repo=e2e_repository.repo)


@pytest.mark.skip_on_ci
async def test_generate_contributing_guidelines_elastic_elasticsearch(
    contributing_mcp_client: Client[FastMCPTransport],
) -> None:
    owner = "elastic"
    repo = "elasticsearch"

    call_tool_result: CallToolResult = await contributing_mcp_client.call_tool(
        "generate_contributing_guidelines",
        arguments={"owner": owner, "repo": repo},
    )

    contributing = get_contributing_from_result(call_tool_result=call_tool_result)
    assert contributing is not None
    assert len(contributing) > 200
    write_contributing_to_file(contributing=contributing, owner=owner, repo=repo)
