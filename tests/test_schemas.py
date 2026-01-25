"""Tests for Pydantic schemas."""

from __future__ import annotations

import pytest
from faker import Faker
from pydantic import ValidationError

from backend.app.schemas import (
    AgentRunDeferred,
    AgentRunFinal,
    AgentRunRequest,
    FileDiff,
    FsApplyPatchArgs,
    FsWriteArgs,
    ShellRunArgs,
)

fake = Faker()


def test_agent_run_request_validation() -> None:
    """Test AgentRunRequest validation."""
    request = AgentRunRequest(
        session_id=fake.uuid4(),
        prompt=fake.text(),
        workspace_root=fake.file_path(absolute=True),
        deferred_results=None,
    )

    assert request.session_id
    assert request.prompt
    assert request.workspace_root
    assert request.deferred_results is None


def test_agent_run_request_with_deferred() -> None:
    """Test AgentRunRequest with deferred results."""
    deferred_data = {"key": "value", "status": "approved"}
    request = AgentRunRequest(
        session_id=fake.uuid4(),
        prompt=fake.text(),
        workspace_root=fake.file_path(absolute=True),
        deferred_results=deferred_data,
    )

    assert request.deferred_results == deferred_data


def test_agent_run_request_missing_required_fields() -> None:
    """Test that missing required fields raises validation error."""
    with pytest.raises(ValidationError):
        AgentRunRequest(
            session_id=fake.uuid4(),
            # Missing prompt
            workspace_root=fake.file_path(absolute=True),
        )


def test_agent_run_final_creation() -> None:
    """Test creating AgentRunFinal."""
    message = fake.text()
    final = AgentRunFinal(message=message)

    assert final.kind == "final"
    assert final.message == message


def test_agent_run_final_kind_is_literal() -> None:
    """Test that kind is correctly set to 'final'."""
    final = AgentRunFinal(message=fake.text())
    assert final.kind == "final"

    # Serialize and check
    data = final.model_dump()
    assert data["kind"] == "final"


def test_agent_run_deferred_creation() -> None:
    """Test creating AgentRunDeferred."""
    deferred_reqs = {"approval_required": {"command": "rm file.txt", "reason": "destructive"}}
    deferred = AgentRunDeferred(deferred_requests=deferred_reqs)

    assert deferred.kind == "deferred"
    assert deferred.deferred_requests == deferred_reqs


def test_agent_run_deferred_kind_is_literal() -> None:
    """Test that kind is correctly set to 'deferred'."""
    deferred = AgentRunDeferred(deferred_requests={})
    assert deferred.kind == "deferred"

    # Serialize and check
    data = deferred.model_dump()
    assert data["kind"] == "deferred"


def test_file_diff_creation() -> None:
    """Test creating FileDiff."""
    diff = FileDiff(
        file_path=fake.file_path(),
        original_content=fake.text(),
        new_content=fake.text(),
        description=fake.sentence(),
    )

    assert diff.file_path
    assert diff.original_content
    assert diff.new_content
    assert diff.description


def test_file_diff_with_realistic_content() -> None:
    """Test FileDiff with realistic code content."""
    diff = FileDiff(
        file_path="src/main.py",
        original_content='def main():\n    print("Hello")\n',
        new_content='def main():\n    print("Hello, World!")\n',
        description="Updated greeting message",
    )

    assert "main.py" in diff.file_path
    assert "Hello" in diff.original_content
    assert "Hello, World!" in diff.new_content


def test_fs_write_args_creation() -> None:
    """Test creating FsWriteArgs."""
    args = FsWriteArgs(
        path=fake.file_path(),
        content=fake.text(),
        reason=fake.sentence(),
    )

    assert args.path
    assert args.content
    assert args.reason


def test_fs_apply_patch_args_creation() -> None:
    """Test creating FsApplyPatchArgs."""
    patch = """
--- a/file.txt
+++ b/file.txt
@@ -1,3 +1,3 @@
-old line
+new line
"""
    args = FsApplyPatchArgs(
        path=fake.file_path(),
        patch=patch,
        reason=fake.sentence(),
    )

    assert args.path
    assert args.patch
    assert args.reason
    assert "---" in args.patch


def test_shell_run_args_defaults() -> None:
    """Test ShellRunArgs default values."""
    args = ShellRunArgs(command="ls -la")

    assert args.command == "ls -la"
    assert args.timeout_sec == 900
    assert args.cwd == "."
    assert args.allow_network is False


def test_shell_run_args_custom_values() -> None:
    """Test ShellRunArgs with custom values."""
    args = ShellRunArgs(
        command="python script.py",
        timeout_sec=60,
        cwd="src",
        allow_network=True,
    )

    assert args.command == "python script.py"
    assert args.timeout_sec == 60
    assert args.cwd == "src"
    assert args.allow_network is True


def test_shell_run_args_validation() -> None:
    """Test ShellRunArgs validation."""
    with pytest.raises(ValidationError):
        ShellRunArgs()  # Missing required command


def test_schemas_serialization() -> None:
    """Test that schemas can be serialized to JSON."""
    request = AgentRunRequest(
        session_id=fake.uuid4(),
        prompt=fake.text(),
        workspace_root="/tmp/workspace",
    )

    # Serialize to dict
    data = request.model_dump()
    assert isinstance(data, dict)
    assert "session_id" in data
    assert "prompt" in data
    assert "workspace_root" in data

    # Serialize to JSON
    json_str = request.model_dump_json()
    assert isinstance(json_str, str)
    assert "session_id" in json_str


def test_schemas_deserialization() -> None:
    """Test that schemas can be deserialized from JSON."""
    data = {
        "session_id": fake.uuid4(),
        "prompt": fake.text(),
        "workspace_root": "/tmp/workspace",
        "deferred_results": None,
    }

    request = AgentRunRequest(**data)
    assert request.session_id == data["session_id"]
    assert request.prompt == data["prompt"]
    assert request.workspace_root == data["workspace_root"]


def test_all_schemas_have_repr() -> None:
    """Test that all schemas have string representation."""
    schemas = [
        AgentRunRequest(
            session_id=fake.uuid4(),
            prompt=fake.text(),
            workspace_root="/tmp/workspace",
        ),
        AgentRunFinal(message=fake.text()),
        AgentRunDeferred(deferred_requests={}),
        FileDiff(
            file_path=fake.file_path(),
            original_content=fake.text(),
            new_content=fake.text(),
            description=fake.sentence(),
        ),
        FsWriteArgs(path=fake.file_path(), content=fake.text(), reason=fake.sentence()),
        FsApplyPatchArgs(path=fake.file_path(), patch="diff content", reason=fake.sentence()),
        ShellRunArgs(command="ls"),
    ]

    for schema in schemas:
        assert isinstance(repr(schema), str)
        assert len(repr(schema)) > 0
