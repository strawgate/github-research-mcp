"""GraphQL models for pull request reviews and recent merged PRs."""

from datetime import datetime
from textwrap import dedent
from typing import Any, override

from pydantic import BaseModel, Field, field_serializer, field_validator
from pydantic.aliases import AliasChoices

from github_research_mcp.models.graphql.base import BaseGqlQuery, extract_nodes
from github_research_mcp.models.graphql.fragments import Actor, Label


class ReviewComment(BaseModel):
    """A code-level review comment on a pull request."""

    body: str
    path: str
    author: Actor
    author_association: str = Field(validation_alias="authorAssociation")
    created_at: datetime = Field(validation_alias="createdAt")

    @field_serializer("created_at")
    def serialize_datetime(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.isoformat()

    @staticmethod
    def graphql_fragments() -> set[str]:
        fragment = """
            fragment gqlReviewComment on PullRequestReviewComment {
                body
                path
                author {
                    ...gqlActor
                }
                authorAssociation
                createdAt
            }
            """
        return {dedent(text=fragment), *Actor.graphql_fragments()}


class Review(BaseModel):
    """A pull request review (approval, request changes, or comment)."""

    author: Actor | None = None
    author_association: str = Field(validation_alias="authorAssociation")
    state: str  # APPROVED, CHANGES_REQUESTED, COMMENTED, DISMISSED, PENDING
    body: str | None = None
    submitted_at: datetime | None = Field(default=None, validation_alias="submittedAt")
    comments: list[ReviewComment] = Field(default_factory=list)

    @field_validator("comments", mode="before")
    @classmethod
    def flatten_comments(cls, value: Any) -> list[ReviewComment]:  # pyright: ignore[reportAny]
        if value is None:
            return []
        return extract_nodes(value)

    @field_serializer("submitted_at")
    def serialize_datetime(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.isoformat()

    @staticmethod
    def graphql_fragments() -> set[str]:
        fragment = """
            fragment gqlReview on PullRequestReview {
                author {
                    ...gqlActor
                }
                authorAssociation
                state
                body
                submittedAt
                comments(first: 10) {
                    nodes {
                        ...gqlReviewComment
                    }
                }
            }
            """
        return {dedent(text=fragment), *Actor.graphql_fragments(), *ReviewComment.graphql_fragments()}


# ============================================================================
# Lightweight PR Summary (for listing PRs with counts)
# ============================================================================


def _extract_total_count(value: Any) -> int:  # pyright: ignore[reportAny]
    """Extract totalCount from a GraphQL connection object like { totalCount: 5 }."""
    if value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, dict) and "totalCount" in value:
        return int(value["totalCount"])
    return 0


class PullRequestSummary(BaseModel):
    """Lightweight pull request summary with review/comment counts for quick listing."""

    number: int
    url: str
    title: str
    state: str
    merged: bool
    author: Actor
    # FIRST_TIME_CONTRIBUTOR, FIRST_TIMER, CONTRIBUTOR, COLLABORATOR, MEMBER, OWNER, NONE
    author_association: str = Field(default="NONE", validation_alias=AliasChoices("authorAssociation", "author_association"))
    created_at: datetime = Field(validation_alias=AliasChoices("createdAt", "created_at"))
    merged_at: datetime | None = Field(default=None, validation_alias=AliasChoices("mergedAt", "merged_at"))
    closed_at: datetime | None = Field(default=None, validation_alias=AliasChoices("closedAt", "closed_at"))
    labels: list[Label] = Field(default_factory=list)

    # Counts - lightweight alternatives to fetching full content
    additions: int = 0
    deletions: int = 0
    changed_files: int = Field(default=0, validation_alias=AliasChoices("changedFiles", "changed_files"))
    comments_count: int = Field(default=0, validation_alias=AliasChoices("commentsCount", "comments_count"))
    review_comments_count: int = Field(default=0, validation_alias=AliasChoices("reviewCommentsCount", "review_comments_count"))
    reviews_count: int = Field(default=0, validation_alias=AliasChoices("reviewsCount", "reviews_count"))
    approvals_count: int = Field(default=0, validation_alias=AliasChoices("approvalsCount", "approvals_count"))
    changes_requested_count: int = Field(default=0, validation_alias=AliasChoices("changesRequestedCount", "changes_requested_count"))

    def is_external_contributor(self) -> bool:
        """Check if PR is from an external contributor (not a team member)."""
        # MEMBER and OWNER are team members, everything else is external
        return self.author_association not in ("MEMBER", "OWNER")

    def is_first_time_contributor(self) -> bool:
        """Check if PR is from a first-time contributor."""
        return self.author_association in ("FIRST_TIME_CONTRIBUTOR", "FIRST_TIMER")

    @field_validator("labels", mode="before")
    @classmethod
    def flatten_labels(cls, value: Any) -> list[Label]:  # pyright: ignore[reportAny]
        if value is None:
            return []
        return extract_nodes(value)

    @field_validator(
        "comments_count",
        "review_comments_count",
        "reviews_count",
        "approvals_count",
        "changes_requested_count",
        mode="before",
    )
    @classmethod
    def extract_count(cls, value: Any) -> int:  # pyright: ignore[reportAny]
        return _extract_total_count(value)

    @field_serializer("created_at", "merged_at", "closed_at")
    def serialize_datetime(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.isoformat()

    @staticmethod
    def graphql_fragments() -> set[str]:
        return {*Actor.graphql_fragments(), *Label.graphql_fragments()}


class GqlListPullRequestsRepository(BaseModel):
    """Repository wrapper for pull requests list query."""

    pull_requests: list[PullRequestSummary] = Field(validation_alias="pullRequests")

    @field_validator("pull_requests", mode="before")
    @classmethod
    def flatten_pull_requests(cls, value: Any) -> list[PullRequestSummary]:  # pyright: ignore[reportAny]
        if value is None:
            return []
        return extract_nodes(value)

    @staticmethod
    def graphql_fragments() -> set[str]:
        return PullRequestSummary.graphql_fragments()


class GqlListPullRequests(BaseGqlQuery):
    """Lightweight query to list PRs with counts (no full review content).

    Supports filtering by state: OPEN, CLOSED (includes merged), MERGED.
    """

    repository: GqlListPullRequestsRepository

    @staticmethod
    @override
    def graphql_fragments() -> set[str]:
        return GqlListPullRequestsRepository.graphql_fragments()

    @staticmethod
    @override
    def graphql_query() -> str:
        fragments = "\n".join(GqlListPullRequests.graphql_fragments())

        query = """
            query GqlListPullRequests(
                $owner: String!
                $repo: String!
                $limit: Int!
                $states: [PullRequestState!]
            ) {
                repository(owner: $owner, name: $repo) {
                    pullRequests(
                        states: $states
                        orderBy: {field: UPDATED_AT, direction: DESC}
                        first: $limit
                    ) {
                        nodes {
                            number
                            url
                            title
                            state
                            merged
                            mergedAt
                            createdAt
                            closedAt
                            additions
                            deletions
                            changedFiles
                            author {
                                ...gqlActor
                            }
                            authorAssociation
                            labels(first: 10) {
                                nodes {
                                    ...gqlLabelName
                                }
                            }
                            commentsCount: comments {
                                totalCount
                            }
                            reviewCommentsCount: reviewThreads {
                                totalCount
                            }
                            reviewsCount: reviews {
                                totalCount
                            }
                            approvalsCount: reviews(states: [APPROVED]) {
                                totalCount
                            }
                            changesRequestedCount: reviews(states: [CHANGES_REQUESTED]) {
                                totalCount
                            }
                        }
                    }
                }
            }
        """
        return fragments + "\n" + dedent(text=query)

    @staticmethod
    def to_graphql_query_variables(
        owner: str,
        repo: str,
        limit: int = 100,
        states: list[str] | None = None,
    ) -> dict[str, Any]:
        return {
            "owner": owner,
            "repo": repo,
            "limit": limit,
            "states": states or ["CLOSED"],
        }
