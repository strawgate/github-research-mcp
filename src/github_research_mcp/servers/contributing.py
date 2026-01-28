"""Contributing server for generating CONTRIBUTING.md using FastMCP 3.0 sampling."""

import asyncio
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
from github_research_mcp.models.graphql.issue_or_pull_request import GqlPullRequestWithDetails
from github_research_mcp.models.graphql.pull_request_reviews import PullRequestSummary
from github_research_mcp.models.repository.tree import PrunedRepositoryTree, RepositoryTree
from github_research_mcp.sampling.utility import sampling_tool_from_tool
from github_research_mcp.servers.code import CodeServer
from github_research_mcp.servers.prompts.generate_contributing import CONTRIBUTING_SYSTEM_PROMPT
from github_research_mcp.servers.research import ResearchServer
from github_research_mcp.servers.shared.annotations import OWNER, REPO

if TYPE_CHECKING:
    from types import CoroutineType

    from fastmcp.server.context import Context

# Constants
DEFAULT_DETAILED_PRS_LIMIT = 10  # Target: PRs with review content to include
DEFAULT_DETAILED_PRS_FETCH = 30  # Fetch more to filter down to ones with content
DEFAULT_DETAILED_REVIEWS_LIMIT = 10  # Reviews per detailed PR
DEFAULT_PR_LIST_LIMIT = 100  # All closed PRs (merged + not merged) - GraphQL limit is 100
REPOSITORY_TREE_DEPTH = 3  # Depth for repository tree display
BODY_TRUNCATE_LENGTH = 500  # Max chars for PR body preview
COMMENT_TRUNCATE_LENGTH = 300  # Max chars for review comment preview


class ContributingGuidelines(BaseModel):
    """Structured output for CONTRIBUTING.md generation."""

    name: str = Field(description="The name of the repository.")
    full_name: str = Field(description="The full name of the repository (owner/repo).")
    description: str | None = Field(default=None, description="The repository description.")
    contributing_md: str = Field(
        description=(
            "The generated CONTRIBUTING.md content. Should be comprehensive with 25-40 specific traps "
            "across multiple categories, each with examples and PR citations. Target 2000-4000 words."
        )
    )


def pr_has_review_content(pr: GqlPullRequestWithDetails) -> bool:
    """Check if a PR has any reviews with actual content (body or code comments)."""
    return any(review.body or review.comments for review in pr.reviews)


def pr_summary_has_comments(pr: PullRequestSummary) -> bool:
    """Check if a PR summary has any comments or review comments."""
    return (pr.comments_count + pr.review_comments_count) > 0


def dump_model_as_yaml(model: BaseModel | list[Any], /) -> str:
    """Dump a Pydantic model or sequence of models as YAML."""
    if isinstance(model, BaseModel):
        return yaml.safe_dump(model.model_dump(), sort_keys=False, indent=1, width=400)

    return "\n---\n".join([yaml.safe_dump(item.model_dump(), sort_keys=False, indent=1, width=400) for item in model])


def summarize_detailed_pr(pr: GqlPullRequestWithDetails) -> dict[str, Any]:
    """Create a detailed summary of a PR including review content.

    Includes actual review feedback which reveals:
    - What maintainers commonly ask for
    - Common contributor mistakes
    - Code style/quality expectations
    """
    review_states: dict[str, int] = {}
    reviews_content: list[dict[str, Any]] = []

    for review in pr.reviews:
        state = review.state
        review_states[state] = review_states.get(state, 0) + 1

        # Include actual review content - this is the valuable part!
        review_data: dict[str, Any] = {
            "state": state,
            "author": review.author.login if review.author else "unknown",
        }

        # Include review body if present (the overall review comment)
        if review.body:
            review_data["body"] = review.body[:BODY_TRUNCATE_LENGTH] + "..." if len(review.body) > BODY_TRUNCATE_LENGTH else review.body

        # Include code-level comments (specific feedback on files/lines)
        if review.comments:
            review_data["code_comments"] = [
                {
                    "path": comment.path,
                    "body": (
                        comment.body[:COMMENT_TRUNCATE_LENGTH] + "..." if len(comment.body) > COMMENT_TRUNCATE_LENGTH else comment.body
                    ),
                }
                for comment in review.comments[:5]  # Limit to 5 comments per review
            ]

        # Only include reviews that have substantive content
        if review.body or review.comments:
            reviews_content.append(review_data)

    return {
        "number": pr.number,
        "title": pr.title,
        "author": pr.author.login if pr.author else "unknown",
        "labels": [label.name for label in pr.labels],
        "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
        "review_states": review_states,
        "body_preview": pr.body[:BODY_TRUNCATE_LENGTH] + "..." if len(pr.body) > BODY_TRUNCATE_LENGTH else pr.body,
        "reviews": reviews_content,  # Actual review feedback!
    }


def get_pr_total_comments(pr: PullRequestSummary) -> int:
    """Get total comments (comments + review comments) for sorting."""
    return pr.comments_count + pr.review_comments_count


def format_pr_list_line(pr: PullRequestSummary) -> str:
    """Format a PR as a compact one-liner for investigation.

    Format: '#123: Title (15 comments, MERGED)'
    Sorted by comment count - higher = more discussion = more likely to reveal traps.
    """
    total_comments = get_pr_total_comments(pr)
    state = "MERGED" if pr.merged else "CLOSED"
    return f"#{pr.number}: {pr.title} ({total_comments} comments, {state})"


class ContributingServer:
    """Server for generating CONTRIBUTING.md using FastMCP 3.0 sampling.

    Uses the same architecture as AgentsMdServer but focuses on analyzing
    contribution patterns from merged PRs and existing documentation.
    """

    def __init__(self, research_server: ResearchServer, code_server: CodeServer, logger: Logger | None = None):
        self.logger: Logger = logger or get_logger(name=__name__)
        self.research_server: ResearchServer = research_server
        self.code_server: CodeServer = code_server

    def register_tools(self, fastmcp: FastMCP[Any]) -> FastMCP[Any]:
        """Register the generate_contributing_guidelines tool with the FastMCP instance."""
        _ = fastmcp.add_tool(tool=Tool.from_function(fn=self.generate_contributing_guidelines))
        return fastmcp

    async def _get_contribution_context(self, repository: Repository, owner: OWNER, repo: REPO) -> str:
        """Gather initial context for the contribution guidelines prompt."""
        # Phase 1: Fetch PR list, tree, and contribution files in parallel
        list_tasks: tuple[
            CoroutineType[Any, Any, list[PullRequestSummary]],
            CoroutineType[Any, Any, RepositoryTree],
            CoroutineType[Any, Any, list[RepositoryFileWithContent]],
        ] = (
            self.research_server.research_client.list_pull_requests(
                owner=owner,
                repo=repo,
                limit=DEFAULT_PR_LIST_LIMIT,
                states=["CLOSED"],  # Includes both merged and non-merged
            ),
            self.research_server.research_client.get_repository_tree(owner=owner, repo=repo),
            self._get_contribution_files(owner=owner, repo=repo),
        )

        all_closed_prs, repository_tree, contribution_files = await asyncio.gather(*list_tasks)

        # Phase 2: Fetch detailed info (with reviews) for top PRs by comment count
        prs_with_comments = sorted(
            [pr for pr in all_closed_prs if pr_summary_has_comments(pr)],
            key=get_pr_total_comments,
            reverse=True,
        )[:DEFAULT_DETAILED_PRS_FETCH]

        # Fetch full details with reviews in parallel
        detail_tasks = [
            self.research_server.research_client.get_pull_request(
                owner=owner,
                repo=repo,
                pull_request_number=pr.number,
                limit_reviews=DEFAULT_DETAILED_REVIEWS_LIMIT,
            )
            for pr in prs_with_comments
        ]
        detailed_prs_raw: list[GqlPullRequestWithDetails | None] = await asyncio.gather(*detail_tasks)

        # Filter detailed PRs to ones with actual review content (and filter out None)
        detailed_prs = [pr for pr in detailed_prs_raw if pr is not None and pr_has_review_content(pr)][:DEFAULT_DETAILED_PRS_LIMIT]
        detailed_pr_numbers = {pr.number for pr in detailed_prs}

        # Filter to PRs with comments, excluding ones we already have detailed info for
        all_prs = [pr for pr in all_closed_prs if pr_summary_has_comments(pr) and pr.number not in detailed_pr_numbers]

        # Split into first-time, external, and internal contributors
        first_time_prs = sorted(
            [pr for pr in all_prs if pr.is_first_time_contributor()],
            key=get_pr_total_comments,
            reverse=True,
        )
        external_prs = sorted(
            [pr for pr in all_prs if pr.is_external_contributor() and not pr.is_first_time_contributor()],
            key=get_pr_total_comments,
            reverse=True,
        )
        internal_prs = sorted(
            [pr for pr in all_prs if not pr.is_external_contributor()],
            key=get_pr_total_comments,
            reverse=True,
        )

        self.logger.info(
            f"Fetched contribution context for {owner}/{repo}: "
            f"{len(detailed_prs)}/{len(detailed_prs_raw)} detailed PRs with reviews, "
            f"{len(first_time_prs)} first-time, {len(external_prs)} external, {len(internal_prs)} internal PRs, "
            f"{len(contribution_files)} contribution files"
        )

        # Full summaries for the detailed PRs
        detailed_pr_summaries = [summarize_detailed_pr(pr) for pr in detailed_prs]

        # Condensed lists split by contributor type
        first_time_pr_lines = [format_pr_list_line(pr) for pr in first_time_prs]
        external_pr_lines = [format_pr_list_line(pr) for pr in external_prs]
        internal_pr_lines = [format_pr_list_line(pr) for pr in internal_prs]

        # Build list of contribution file paths for the output
        contribution_file_paths = [f.path for f in contribution_files] if contribution_files else []

        return f"""# Repository Information

## Metadata
{dump_model_as_yaml(repository)}

## Contributor Documentation Files
These files contain documented contribution requirements. In your output, just LIST these files
so contributors can reference them - do NOT repeat their contents in your traps section.
{chr(10).join(f"- {f}" for f in contribution_file_paths) if contribution_file_paths else "No contribution documentation files found."}

### File Contents (for your reference only)
{dump_model_as_yaml(contribution_files) if contribution_files else ""}

## First-Time Contributor PRs ({len(first_time_pr_lines)} PRs) - HIGHEST PRIORITY
First-time contributors hit the most traps. These are your best source!
{chr(10).join(first_time_pr_lines) if first_time_pr_lines else "No first-time contributor PRs with comments found."}

## External Contributor PRs ({len(external_pr_lines)} PRs) - HIGH PRIORITY
External contributors don't know all the unwritten rules.
{chr(10).join(external_pr_lines) if external_pr_lines else "No external contributor PRs with comments found."}

## Internal/Team Member PRs ({len(internal_pr_lines)} PRs)
Team members may know unwritten rules, but their PRs can still reveal patterns.
{chr(10).join(internal_pr_lines) if internal_pr_lines else "No internal PRs with comments found."}

## Sample PR Reviews ({len(detailed_prs)} PRs with full review content)
Here's detailed feedback from recent PRs to get you started:
```yaml
{yaml.safe_dump(detailed_pr_summaries, sort_keys=False, indent=2, width=400)}
```

## Repository Structure
{self._summarize_repo_structure(repository_tree)}
"""

    async def _get_contribution_files(self, owner: OWNER, repo: REPO) -> list[RepositoryFileWithContent]:
        """Get existing contribution-related files."""
        # Patterns for contribution-related files
        contribution_patterns = [
            "CONTRIBUTING*",
            "CONTRIBUTE*",
            "CODE_OF_CONDUCT*",
            "DEVELOPMENT*",
            "DEVELOPERS*",
            ".github/PULL_REQUEST_TEMPLATE*",
            ".github/ISSUE_TEMPLATE*",
            ".github/CODEOWNERS",
        ]

        tree = await self.research_server.research_client.find_file_paths(
            owner=owner,
            repo=repo,
            include_patterns=contribution_patterns,
            depth=2,  # Check root and .github
            limit_results=20,
        )

        file_paths = tree.file_paths()
        if not file_paths:
            return []

        return await self.research_server.research_client.get_files(
            owner=owner,
            repo=repo,
            paths=file_paths[:10],  # Limit to first 10
            truncate_lines=500,
            truncate_characters=20000,
        )

    def _summarize_repo_structure(self, tree: RepositoryTree) -> str:
        """Summarize repository structure for exploration context."""
        # Show root files
        root_files = f"Root files: {tree.files}" if tree.files else ""

        # Show directory structure (first N levels deep)
        pruned = PrunedRepositoryTree.from_repository_tree(tree, depth=REPOSITORY_TREE_DEPTH)
        directories_yaml = dump_model_as_yaml(pruned.directories)

        return f"""{root_files}

Directory structure (first {REPOSITORY_TREE_DEPTH} levels):
{directories_yaml}"""

    def _get_sampling_tools(self, owner: OWNER, repo: REPO) -> list[SamplingTool]:
        """Create SamplingTools for exploring contribution patterns.

        Uses TransformedTool to hide owner/repo args and set their defaults,
        reusing existing tested CodeServer and GitHubResearchClient methods.
        """
        hide_owner_repo = {
            "owner": ArgTransform(hide=True, default=owner),
            "repo": ArgTransform(hide=True, default=repo),
        }

        # Code server tools
        get_file_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.code_server.get_file),
            transform_args=hide_owner_repo,
        )

        get_files_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.code_server.get_files),
            transform_args=hide_owner_repo,
        )

        find_files_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.code_server.find_files),
            transform_args=hide_owner_repo,
        )

        search_code_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.code_server.search_code),
            transform_args=hide_owner_repo,
        )

        # Research client tools for PR analysis
        get_pull_request_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.research_server.research_client.get_pull_request),
            transform_args=hide_owner_repo,
        )

        get_pull_request_diff_tool = TransformedTool.from_tool(
            tool=Tool.from_function(fn=self.research_server.research_client.get_pull_request_diff),
            transform_args=hide_owner_repo,
        )

        transformed_tools = [
            get_file_tool,
            get_files_tool,
            find_files_tool,
            search_code_tool,
            get_pull_request_tool,
            get_pull_request_diff_tool,
        ]

        return [sampling_tool_from_tool(t, logger=self.logger) for t in transformed_tools]

    async def generate_contributing_guidelines(self, owner: OWNER, repo: REPO) -> ContributingGuidelines:
        """Generate CONTRIBUTING.md guidelines for a repository.

        This tool uses FastMCP 3.0's ctx.sample() with tool calling to analyze
        contribution patterns and generate machine-actionable contribution guidelines.

        It analyzes:
        - Recent merged PRs and their review patterns
        - Existing contributing documentation
        - CI/CD configuration and required checks
        - Code style and testing requirements
        """
        # Get the context for sampling
        ctx: Context = get_context()

        # Get repository metadata
        repository: Repository = await self.research_server.research_client.get_repository(owner=owner, repo=repo)

        # Get initial context
        initial_user_prompt = await self._get_contribution_context(repository=repository, owner=owner, repo=repo)

        # Get the sampling tools with owner/repo bound
        tools = self._get_sampling_tools(owner=owner, repo=repo)

        # Create the full prompt with instructions
        full_prompt = f"""{initial_user_prompt}

# Your Task

## MANDATORY: Investigate PR Reviews
Priority order for finding traps:
1. **First-Time Contributors** - They hit the MOST traps (highest priority!)
2. **External Contributors** - They don't know unwritten rules
3. **Internal/Team Members** - May reveal additional patterns

Call `get_pull_request(pull_request_number=N)` on 30-40 PRs total.
Look for PATTERNS - the same feedback across multiple PRs = definite trap.

You have a large context window - investigate 30-40 PRs minimum!

## Tools Available
- `get_pull_request`: **USE THIS** - get PR details with reviews
- `get_pull_request_diff`: See what changes were made in a PR
- `get_file` / `get_files`: Retrieve file contents (for files NOT already provided above)
- `find_files`: Find files by glob patterns
- `search_code`: Search for code patterns using regex

## Output Requirements
1. **List the contributor documentation files** so readers can reference them directly
2. **Do NOT repeat content from those files** - readers can read them themselves
3. **Focus on undocumented requirements** found in PR reviews - the "unwritten rules"
4. **Target 25-40 specific traps** across 4-6 categories (Code Style, Architecture, Docs, Process, etc.)
5. **Each trap needs**: Category tag, description, example if helpful, PR citations

## Research Strategy
1. **First**: Call `get_pull_request` on 30-40 high-discussion PRs from the list above
2. **Then**: Look for patterns - what do reviewers repeatedly ask for?
3. **Finally**: Document EVERY human-enforced requirement you find (aim for 25-40 traps!)

**CRITICAL**: When you have gathered enough information, you MUST call the `final_response` tool
to provide your output. Do NOT return a text response - you must ALWAYS use the `final_response`
tool to submit the ContributingGuidelines with your generated CONTRIBUTING.md content (2000-4000 words).
"""

        self.logger.info(f"Generating contribution guidelines for {owner}/{repo}. Starting sampling with tools.")

        # Use ctx.sample() with tools and structured output
        result: SamplingResult[ContributingGuidelines] = await ctx.sample(
            messages=full_prompt,
            system_prompt=CONTRIBUTING_SYSTEM_PROMPT,
            tools=tools,
            result_type=ContributingGuidelines,
            max_tokens=20000,
            temperature=0.3,
            model_preferences=ModelPreferences(hints=[ModelHint(name="gemini-3-flash-preview")]),
        )

        self.logger.info(f"Generating contribution guidelines for {owner}/{repo}. Generation complete.")

        return result.result
