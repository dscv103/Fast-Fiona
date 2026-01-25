"""Tests for ToolExecutor agent module."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from faker import Faker

from backend.app.agent import ApprovalRequired, ToolExecutor
from backend.app.deps import CodingDependencies
from backend.app.schemas import Failure, Success
from backend.app.tools.shell import ShellResult

fake = Faker()


@pytest.fixture
def agent_tmp_workspace(tmp_path: Path) -> Path:
    """Create a temporary workspace directory for ToolExecutor tests."""
    # Create minimal workspace structure (simpler than conftest.py version)
    (tmp_path / "README.md").write_text("# Test Project\n")
    return tmp_path


@pytest.fixture
def agent_coding_deps(agent_tmp_workspace: Path) -> CodingDependencies:
    """Create CodingDependencies for ToolExecutor tests."""
    return CodingDependencies(
        workspace_root=agent_tmp_workspace,
        session_id=fake.uuid4(),
    )


@pytest.fixture
def executor(agent_coding_deps: CodingDependencies) -> ToolExecutor:
    """Create ToolExecutor for testing."""
    return ToolExecutor(
        deps=agent_coding_deps,
        session_id=fake.uuid4(),
    )


class TestExecuteShellResult:
    """Tests for execute_shell returning Result type."""

    @pytest.mark.anyio
    async def test_execute_shell_success_returns_success(self, executor: ToolExecutor) -> None:
        """Test execute_shell returns Success for successful command."""
        mock_result = ShellResult(
            exit_code=0,
            stdout="file1.txt\nfile2.txt\n",
            stderr="",
            timed_out=False,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("ls -la")

        assert isinstance(result, Success)
        assert result.is_success() is True
        assert result.is_failure() is False
        assert "STDOUT:" in result.value
        assert "file1.txt" in result.value
        assert "EXIT CODE: 0" in result.value

    @pytest.mark.anyio
    async def test_execute_shell_with_stderr_returns_success(self, executor: ToolExecutor) -> None:
        """Test execute_shell returns Success even with stderr output."""
        mock_result = ShellResult(
            exit_code=0,
            stdout="output",
            stderr="warning: some warning",
            timed_out=False,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("some_command")

        assert isinstance(result, Success)
        assert "STDOUT:" in result.value
        assert "STDERR:" in result.value
        assert "warning: some warning" in result.value
        assert "EXIT CODE: 0" in result.value

    @pytest.mark.anyio
    async def test_execute_shell_nonzero_exit_returns_success(self, executor: ToolExecutor) -> None:
        """Test execute_shell returns Success for non-zero exit code (not timeout)."""
        mock_result = ShellResult(
            exit_code=1,
            stdout="",
            stderr="error: command failed",
            timed_out=False,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("failing_command")

        # Non-zero exit is still Success (the command completed)
        assert isinstance(result, Success)
        assert "EXIT CODE: 1" in result.value
        assert "error: command failed" in result.value

    @pytest.mark.anyio
    async def test_execute_shell_timeout_returns_failure(self, executor: ToolExecutor) -> None:
        """Test execute_shell returns Failure for timed out command."""
        mock_result = ShellResult(
            exit_code=-1,
            stdout="",
            stderr="Command timed out after 10 seconds",
            timed_out=True,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("slow_command", timeout_sec=10)

        assert isinstance(result, Failure)
        assert result.is_success() is False
        assert result.is_failure() is True
        assert "TIMEOUT:" in result.error
        assert "timed out" in result.error

    @pytest.mark.anyio
    async def test_execute_shell_approval_required_raises(self, executor: ToolExecutor) -> None:
        """Test execute_shell raises ApprovalRequired for restricted commands."""
        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            side_effect=PermissionError("Command requires human approval: rm file"),
        ):
            with pytest.raises(ApprovalRequired) as exc_info:
                await executor.execute_shell("rm file")

        assert exc_info.value.tool_name == "execute_shell"
        assert "command" in exc_info.value.arguments
        assert exc_info.value.arguments["command"] == "rm file"

    @pytest.mark.anyio
    async def test_execute_shell_value_error_propagates(self, executor: ToolExecutor) -> None:
        """Test ValueError correctly propagates and is not converted to Result."""
        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            side_effect=ValueError("Command not allowed: malicious_cmd"),
        ):
            with pytest.raises(ValueError) as exc_info:
                await executor.execute_shell("malicious_cmd")

        assert "Command not allowed" in str(exc_info.value)

    @pytest.mark.anyio
    async def test_execute_shell_result_pattern_matching(self, executor: ToolExecutor) -> None:
        """Test Result can be used with pattern matching."""
        mock_result = ShellResult(
            exit_code=0,
            stdout="success output",
            stderr="",
            timed_out=False,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("echo test")

        # Test pattern matching
        match result:
            case Success(value=output):
                assert "success output" in output
            case Failure(error=err):
                pytest.fail(f"Expected Success, got Failure: {err}")

    @pytest.mark.anyio
    async def test_execute_shell_timeout_pattern_matching(self, executor: ToolExecutor) -> None:
        """Test Failure result can be used with pattern matching."""
        mock_result = ShellResult(
            exit_code=-1,
            stdout="",
            stderr="timed out",
            timed_out=True,
        )

        with patch(
            "backend.app.agent.shell.execute_shell",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            result = await executor.execute_shell("slow", timeout_sec=1)

        # Test pattern matching
        match result:
            case Success(value=output):
                pytest.fail(f"Expected Failure, got Success: {output}")
            case Failure(error=err):
                assert "TIMEOUT" in err


class TestFormatShellOutput:
    """Tests for _format_shell_output helper method."""

    def test_format_with_stdout_only(self, executor: ToolExecutor) -> None:
        """Test formatting with only stdout."""
        result = ShellResult(
            exit_code=0,
            stdout="hello world",
            stderr="",
            timed_out=False,
        )

        output = executor._format_shell_output(result)

        assert "STDOUT:" in output
        assert "hello world" in output
        assert "STDERR:" not in output
        assert "EXIT CODE: 0" in output

    def test_format_with_stderr_only(self, executor: ToolExecutor) -> None:
        """Test formatting with only stderr."""
        result = ShellResult(
            exit_code=1,
            stdout="",
            stderr="error message",
            timed_out=False,
        )

        output = executor._format_shell_output(result)

        assert "STDOUT:" not in output
        assert "STDERR:" in output
        assert "error message" in output
        assert "EXIT CODE: 1" in output

    def test_format_with_both_stdout_and_stderr(self, executor: ToolExecutor) -> None:
        """Test formatting with both stdout and stderr."""
        result = ShellResult(
            exit_code=0,
            stdout="output line",
            stderr="warning line",
            timed_out=False,
        )

        output = executor._format_shell_output(result)

        assert "STDOUT:" in output
        assert "output line" in output
        assert "STDERR:" in output
        assert "warning line" in output
        assert "EXIT CODE: 0" in output

    def test_format_with_empty_output(self, executor: ToolExecutor) -> None:
        """Test formatting with no stdout or stderr."""
        result = ShellResult(
            exit_code=0,
            stdout="",
            stderr="",
            timed_out=False,
        )

        output = executor._format_shell_output(result)

        assert "STDOUT:" not in output
        assert "STDERR:" not in output
        assert "EXIT CODE: 0" in output


class TestApprovalRequired:
    """Tests for ApprovalRequired exception."""

    def test_approval_required_creation(self) -> None:
        """Test creating ApprovalRequired exception."""
        exception = ApprovalRequired(
            tool_name="execute_shell",
            arguments={"command": "rm -rf /"},
            reason="Destructive command",
        )

        assert exception.tool_name == "execute_shell"
        assert exception.arguments == {"command": "rm -rf /"}
        assert exception.reason == "Destructive command"

    def test_approval_required_str(self) -> None:
        """Test ApprovalRequired string representation."""
        exception = ApprovalRequired(
            tool_name="execute_shell",
            arguments={"command": "rm file"},
            reason="Requires approval",
        )

        message = str(exception)

        assert "execute_shell" in message
        assert "Requires approval" in message
        assert "command" in message

    def test_approval_required_is_exception(self) -> None:
        """Test that ApprovalRequired is an exception."""
        exception = ApprovalRequired(
            tool_name="test_tool",
            arguments={},
            reason="test",
        )

        assert isinstance(exception, Exception)

        # Can be raised
        with pytest.raises(ApprovalRequired):
            raise exception
