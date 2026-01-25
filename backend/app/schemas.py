"""
Pydantic request/response models for the coding agent API.

This module defines the data models for API requests and responses using Pydantic
for validation and serialization.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    """Request to run the coding agent."""

    session_id: str
    prompt: str
    workspace_root: str  # absolute path
    deferred_results: dict[str, Any] | None = None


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
    max_matches: int = 100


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
