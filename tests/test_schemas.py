"""Tests for Pydantic schemas."""

from __future__ import annotations

import pytest
from faker import Faker
from pydantic import ValidationError

from backend.app.schemas import (
    AgentRunDeferred,
    AgentRunFinal,
    AgentRunRequest,
    Failure,
    FileDiff,
    FsWriteArgs,
    ShellRunArgs,
    Success,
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
    from backend.app.schemas import DeferredToolRequest

    tool_call_id = fake.uuid4()
    deferred_request = DeferredToolRequest(
        tool_call_id=tool_call_id,
        tool_name="execute_shell",
        arguments={"command": "rm file.txt"},
        reason="destructive",
    )
    deferred = AgentRunDeferred(deferred_requests={tool_call_id: deferred_request})

    assert deferred.kind == "deferred"
    assert tool_call_id in deferred.deferred_requests
    assert deferred.deferred_requests[tool_call_id].tool_name == "execute_shell"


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
        ShellRunArgs(command="ls"),
    ]

    for schema in schemas:
        assert isinstance(repr(schema), str)
        assert len(repr(schema)) > 0


# Result type pattern tests
# -----------------------------------------------------------------------------


def test_success_creation() -> None:
    """Test creating a Success result."""
    value = fake.text()
    result = Success(value=value)

    assert result.value == value
    assert result.is_success() is True
    assert result.is_failure() is False


def test_failure_creation() -> None:
    """Test creating a Failure result."""
    error = fake.sentence()
    result = Failure(error=error)

    assert result.error == error
    assert result.is_success() is False
    assert result.is_failure() is True


def test_success_with_different_types() -> None:
    """Test Success with various value types."""
    # String value
    str_result = Success(value="output text")
    assert str_result.value == "output text"

    # Dict value
    dict_value = {"key": fake.word(), "count": fake.random_int(1, 100)}
    dict_result = Success(value=dict_value)
    assert dict_result.value == dict_value

    # List value
    list_value = [fake.word() for _ in range(3)]
    list_result = Success(value=list_value)
    assert list_result.value == list_value


def test_failure_with_different_types() -> None:
    """Test Failure with various error types."""
    # String error
    str_result = Failure(error="Command failed")
    assert str_result.error == "Command failed"

    # Dict error
    dict_error = {"code": 1, "message": fake.sentence()}
    dict_result = Failure(error=dict_error)
    assert dict_result.error == dict_error


def test_success_is_immutable() -> None:
    """Test that Success is immutable (frozen)."""
    result = Success(value="test")

    with pytest.raises(AttributeError):
        result.value = "new value"  # type: ignore[misc]


def test_failure_is_immutable() -> None:
    """Test that Failure is immutable (frozen)."""
    result = Failure(error="test error")

    with pytest.raises(AttributeError):
        result.error = "new error"  # type: ignore[misc]


def test_success_repr() -> None:
    """Test Success has a string representation."""
    result = Success(value="test output")
    repr_str = repr(result)

    assert isinstance(repr_str, str)
    assert "Success" in repr_str
    assert "test output" in repr_str


def test_failure_repr() -> None:
    """Test Failure has a string representation."""
    result = Failure(error="test error")
    repr_str = repr(result)

    assert isinstance(repr_str, str)
    assert "Failure" in repr_str
    assert "test error" in repr_str


def test_success_equality() -> None:
    """Test Success equality comparison."""
    result1 = Success(value="same")
    result2 = Success(value="same")
    result3 = Success(value="different")

    assert result1 == result2
    assert result1 != result3


def test_failure_equality() -> None:
    """Test Failure equality comparison."""
    result1 = Failure(error="same error")
    result2 = Failure(error="same error")
    result3 = Failure(error="different error")

    assert result1 == result2
    assert result1 != result3


def test_success_and_failure_are_distinct() -> None:
    """Test that Success and Failure with same content are not equal."""
    success = Success(value="test")
    failure = Failure(error="test")

    assert success != failure


def test_result_pattern_matching() -> None:
    """Test Result types work with pattern matching."""
    success_result: Success[str] | Failure[str] = Success(value="output")
    failure_result: Success[str] | Failure[str] = Failure(error="error")

    # Test success pattern matching
    match success_result:
        case Success(value=v):
            assert v == "output"
        case Failure():
            pytest.fail("Should have matched Success")

    # Test failure pattern matching
    match failure_result:
        case Success():
            pytest.fail("Should have matched Failure")
        case Failure(error=e):
            assert e == "error"


def test_result_isinstance_checks() -> None:
    """Test isinstance checks for Result types."""
    success = Success(value="test")
    failure = Failure(error="error")

    assert isinstance(success, Success)
    assert not isinstance(success, Failure)
    assert isinstance(failure, Failure)
    assert not isinstance(failure, Success)
