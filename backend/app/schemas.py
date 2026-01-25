"""
Pydantic request/response models for the coding agent API.

This module defines the data models for API requests and responses using Pydantic
for validation and serialization.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

# Constants for default limits
DEFAULT_MAX_SEARCH_MATCHES = 100
DEFAULT_MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


class ExecutionMode(str, Enum):
    """
    Execution mode for agent requests.

    Attributes:
        execute: Normal execution mode (default)
        plan_only: Generate a plan without executing
        plan_and_execute: Generate and execute the plan
    """

    execute = "execute"
    plan_only = "plan_only"
    plan_and_execute = "plan_and_execute"


class AgentRunRequest(BaseModel):
    """Request to run the coding agent."""

    session_id: str
    prompt: str
    workspace_root: str  # absolute path
    deferred_results: dict[str, Any] | None = None
    mode: ExecutionMode = ExecutionMode.execute
    plan_id: str | None = Field(
        default=None,
        description="Existing plan ID to continue executing",
    )


class AgentRunFinal(BaseModel):
    """Final response from the agent."""

    kind: Literal["final"] = "final"
    message: str


class DeferredToolRequest(BaseModel):
    """A single deferred tool request requiring approval."""

    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    reason: str


class AgentRunDeferred(BaseModel):
    """Deferred response requiring additional input."""

    kind: Literal["deferred"] = "deferred"
    deferred_requests: dict[str, DeferredToolRequest] = Field(
        description="Map of tool_call_id to deferred request"
    )
    message: str | None = None


class DeferredToolResult(BaseModel):
    """Result of a deferred tool request after approval."""

    tool_call_id: str
    approved: bool
    result: Any | None = None
    error: str | None = None

    @model_validator(mode="after")
    def validate_result_or_error(self) -> Self:
        """Validate that result/error are consistent with approval status."""
        if not self.approved and self.error is None:
            # Set a default error message for rejections
            self.error = "Action rejected by user"
        return self


class FileDiff(BaseModel):
    """Represents a file change with before/after content."""

    file_path: str
    original_content: str
    new_content: str
    description: str


class FsWriteArgs(BaseModel):
    """Arguments for writing a file."""

    path: str
    content: str
    reason: str


class FsApplyPatchArgs(BaseModel):
    """Arguments for applying a patch to a file."""

    path: str
    patch: str
    reason: str


class FsSearchArgs(BaseModel):
    """Arguments for searching files."""

    pattern: str
    directory: str = "."
    file_glob: str = "**/*"
    max_matches: int = DEFAULT_MAX_SEARCH_MATCHES


class ShellRunArgs(BaseModel):
    """Arguments for running a shell command."""

    command: str
    timeout_sec: int = 900
    cwd: str = "."
    allow_network: bool = False


class GitStatusResult(BaseModel):
    """Result of git status command."""

    is_repository: bool
    staged: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)
    untracked: list[str] = Field(default_factory=list)
    error: str | None = None


class GitDiffArgs(BaseModel):
    """Arguments for git diff command."""

    cwd: str = "."
    ref1: str | None = None
    ref2: str | None = None
    file_path: str | None = None


# Plan-related response types


class PlanStatusEnum(str, Enum):
    """
    Status of a plan or plan step for API responses.

    Mirrors backend.app.planning.PlanStatus for API serialization.
    """

    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"
    blocked = "blocked"
    skipped = "skipped"


class AgentRunPlan(BaseModel):
    """Response containing a generated plan."""

    kind: Literal["plan"] = "plan"
    plan_id: str
    title: str
    description: str | None = None
    steps: list[dict[str, Any]] = Field(default_factory=list)
    status: PlanStatusEnum = PlanStatusEnum.pending
    message: str | None = None


class PlanStepResult(BaseModel):
    """Result of executing a single plan step."""

    step_id: str
    status: PlanStatusEnum
    result: str | None = None
    error: str | None = None
