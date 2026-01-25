"""
Pydantic request/response models for the coding agent API.

This module defines the data models for API requests and responses using Pydantic
for validation and serialization.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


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


class AgentRunDeferred(BaseModel):
    """Deferred response requiring additional input."""

    kind: Literal["deferred"] = "deferred"
    deferred_requests: dict[str, Any]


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


class ShellRunArgs(BaseModel):
    """Arguments for running a shell command."""

    command: str
    timeout_sec: int = 900
    cwd: str = "."
    allow_network: bool = False
