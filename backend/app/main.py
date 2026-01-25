"""
FastAPI Application Entry Point.

This module defines the FastAPI application with tool execution and HITL flow support.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app.deps import CodingDependencies
from backend.app.schemas import (
    DEFAULT_MAX_SEARCH_MATCHES,
    AgentRunDeferred,
    AgentRunFinal,
    AgentRunRequest,
    DeferredToolRequest,
    DeferredToolResult,
)
from backend.app.session import get_session_store
from backend.app.tools import fs, git, shell

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Fast-Fiona Coding Agent",
    description="AI-assisted coding workspace backend with HITL support",
    version="0.1.0",
)

# Configure CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, str]:
    """Health check endpoint."""
    return {
        "name": "Fast-Fiona Coding Agent",
        "version": "0.1.0",
        "status": "healthy",
    }


@app.get("/api/health")
async def health() -> dict[str, Any]:
    """Detailed health check with component status."""
    return {
        "status": "healthy",
        "version": "0.1.0",
        "components": {
            "agent": "ready",
            "filesystem": "ready",
            "shell": "ready",
            "git": "ready",
            "session_store": "ready",
        },
        "sessions": {
            "active": get_session_store().get_session_count(),
        },
    }


async def execute_tool_call(
    tool_name: str,
    args: dict[str, Any],
    deps: CodingDependencies,
    session_id: str,
) -> dict[str, Any]:
    """
    Execute a tool call with session tracking.

    Args:
        tool_name: Name of the tool to execute
        args: Arguments for the tool
        deps: Workspace dependencies
        session_id: Current session ID

    Returns:
        Tool execution result

    Raises:
        ValueError: If tool is unknown
        PermissionError: If tool requires approval
    """
    logger.info(f"Executing tool: {tool_name} with args: {args}")

    # Filesystem tools
    if tool_name == "read_file":
        content = await fs.read_file(deps, args["path"])
        return {"success": True, "content": content}

    elif tool_name == "write_file":
        result = await fs.write_file(
            deps,
            args["path"],
            args["content"],
            args.get("reason", "No reason provided"),
        )
        return {"success": True, "message": result}

    elif tool_name == "list_files":
        files = await fs.list_files(deps, args.get("directory", "."))
        return {"success": True, "files": files}

    elif tool_name == "apply_patch":
        result = await fs.apply_patch(
            deps,
            args["path"],
            args["patch"],
            args.get("reason", "No reason provided"),
        )
        return {"success": True, "message": result}

    elif tool_name == "search_files":
        matches = await fs.search_files(
            deps,
            args["pattern"],
            args.get("directory", "."),
            args.get("file_glob", "**/*"),
            args.get("max_matches", DEFAULT_MAX_SEARCH_MATCHES),
        )
        return {"success": True, "matches": matches}

    # Git tools
    elif tool_name == "git_status":
        status = await git.git_status(deps, args.get("cwd", "."))
        return {
            "success": status.is_repository and status.error is None,
            "is_repository": status.is_repository,
            "staged": status.staged,
            "changed": status.changed,
            "untracked": status.untracked,
            "error": status.error,
        }

    elif tool_name == "git_diff":
        diff = await git.git_diff(
            deps,
            args.get("cwd", "."),
            args.get("ref1"),
            args.get("ref2"),
            args.get("file_path"),
        )
        return {"success": True, "diff": diff}

    # Shell tool
    elif tool_name == "execute_shell":
        # Check if command is allowed
        command = args["command"]
        if not shell.is_command_allowed(deps, command):
            raise ValueError(f"Command not allowed: {command}")

        # Check if command requires approval
        if shell.requires_approval(deps, command):
            raise PermissionError(f"Command requires approval: {command}")

        result = await shell.execute_shell(
            deps,
            command,
            args.get("timeout_sec", 900),
            args.get("cwd", "."),
            args.get("allow_network", False),
        )
        return {
            "success": result.exit_code == 0,
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "timed_out": result.timed_out,
        }

    else:
        raise ValueError(f"Unknown tool: {tool_name}")


async def handle_deferred_results(
    session_id: str,
    deferred_results: dict[str, Any],
    deps: CodingDependencies,
) -> dict[str, Any]:
    """
    Process deferred results from user approval.

    Args:
        session_id: Current session ID
        deferred_results: Map of tool_call_id to DeferredToolResult
        deps: Workspace dependencies

    Returns:
        Dictionary with processed results and any new pending approvals
    """
    session_store = get_session_store()
    session = session_store.get(session_id)

    if not session:
        raise ValueError(f"Session not found: {session_id}")

    processed_results: dict[str, Any] = {}
    new_pending: dict[str, DeferredToolRequest] = {}

    for tool_call_id, result_data in deferred_results.items():
        # Parse the result
        result = DeferredToolResult(**result_data)

        logger.info(
            f"Processing deferred result for {tool_call_id}: approved={result.approved}"
        )

        # Check if this tool call was already completed
        if session_store.is_tool_completed(session_id, result.tool_call_id):
            logger.info(f"Tool call {result.tool_call_id} already completed, skipping")
            processed_results[tool_call_id] = {
                "skipped": True,
                "reason": "Already completed",
            }
            continue

        # Get the original pending approval (use .get() to avoid race condition)
        pending_request = session.pending_approvals.get(tool_call_id)
        if pending_request is None:
            logger.warning(
                f"Tool call {tool_call_id} not in pending approvals "
                "(may have been resolved concurrently)"
            )
            processed_results[tool_call_id] = {
                "error": "Tool call not found in pending approvals",
            }
            continue

        if result.approved:
            try:
                # Mark as completed BEFORE execution to prevent double-execution
                # if request times out and client retries
                session_store.mark_tool_completed(session_id, tool_call_id)

                # Execute the approved tool call
                execution_result = await execute_tool_call(
                    pending_request["tool_name"],
                    pending_request["arguments"],
                    deps,
                    session_id,
                )

                processed_results[tool_call_id] = execution_result

                # Resolve approval after successful execution
                session_store.resolve_approval(
                    session_id, tool_call_id, execution_result
                )

            except Exception as e:
                logger.error(f"Error executing approved tool call: {e}")
                processed_results[tool_call_id] = {
                    "success": False,
                    "error": str(e),
                }
                # Still resolve the approval (tool is already marked completed)
                session_store.resolve_approval(session_id, tool_call_id, None)
        else:
            # User rejected the tool call - mark completed to prevent retry
            session_store.mark_tool_completed(session_id, tool_call_id)
            processed_results[tool_call_id] = {
                "success": False,
                "rejected": True,
                "message": "User rejected the action",
            }
            # Resolve the approval
            session_store.resolve_approval(session_id, tool_call_id, None)

    return {
        "processed_results": processed_results,
        "new_pending": new_pending,
    }


@app.post("/api/agent/run")
async def run_agent(request: AgentRunRequest) -> AgentRunFinal | AgentRunDeferred:
    """
    Run the coding agent with HITL support.

    Args:
        request: Agent run request with prompt, workspace info, and optional deferred results

    Returns:
        Final result or deferred response requiring approval

    Raises:
        HTTPException: If workspace is invalid or execution fails
    """
    try:
        # Validate workspace root
        workspace_root = Path(request.workspace_root)
        if not workspace_root.is_absolute():
            raise HTTPException(
                status_code=400,
                detail=f"workspace_root must be absolute: {request.workspace_root}",
            )

        if not workspace_root.exists():
            raise HTTPException(
                status_code=400,
                detail=f"Workspace root does not exist: {workspace_root}",
            )

        if not workspace_root.is_dir():
            raise HTTPException(
                status_code=400,
                detail=f"Workspace root is not a directory: {workspace_root}",
            )

        # Create dependencies
        deps = CodingDependencies(
            workspace_root=workspace_root,
            session_id=request.session_id,
        )

        # Get or create session
        session_store = get_session_store()
        session_store.get_or_create(
            request.session_id,
            str(workspace_root),
        )

        logger.info(
            f"Processing request for session {request.session_id} in {workspace_root}"
        )

        # Handle deferred results if provided
        if request.deferred_results:
            logger.info(f"Processing {len(request.deferred_results)} deferred results")
            deferred_data = await handle_deferred_results(
                request.session_id,
                request.deferred_results,
                deps,
            )

            # If there are new pending approvals, return deferred
            if deferred_data["new_pending"]:
                return AgentRunDeferred(
                    deferred_requests=deferred_data["new_pending"],
                    message="Additional approvals required",
                )

            # All deferred results processed, return final response
            return AgentRunFinal(
                message=f"Processed {len(request.deferred_results)} actions. "
                f"Results: {deferred_data['processed_results']}"
            )

        # MVP: Demonstrate HITL flow with mock tool execution
        # In production, this would call an actual LLM agent

        # Example: Simulate a tool call that requires approval
        if "delete" in request.prompt.lower() or "rm " in request.prompt.lower():
            # Create a mock tool call requiring approval
            tool_call_id = f"tool_{uuid4().hex[:8]}"

            deferred_request = DeferredToolRequest(
                tool_call_id=tool_call_id,
                tool_name="execute_shell",
                arguments={
                    "command": "rm test_file.txt",
                    "cwd": ".",
                },
                reason="Destructive command requires human approval",
            )

            # Add to pending approvals
            session_store.add_pending_approval(
                request.session_id,
                tool_call_id,
                {
                    "tool_name": deferred_request.tool_name,
                    "arguments": deferred_request.arguments,
                    "reason": deferred_request.reason,
                },
            )

            return AgentRunDeferred(
                deferred_requests={tool_call_id: deferred_request},
                message="Command requires approval before execution",
            )

        # Example: Simulate successful tool execution for safe operations
        elif "status" in request.prompt.lower():
            try:
                # Execute git status as a demo
                status_result = await execute_tool_call(
                    "git_status",
                    {"cwd": "."},
                    deps,
                    request.session_id,
                )

                return AgentRunFinal(
                    message=f"Git status: {status_result['staged']} staged, "
                    f"{status_result['changed']} changed, "
                    f"{status_result['untracked']} untracked files"
                )
            except Exception as e:
                logger.error(f"Error executing git status: {e}")
                return AgentRunFinal(
                    message=f"Could not get git status: {str(e)}"
                )

        elif "list" in request.prompt.lower():
            try:
                # Execute list_files as a demo
                list_result = await execute_tool_call(
                    "list_files",
                    {"directory": "."},
                    deps,
                    request.session_id,
                )

                files = list_result["files"]
                return AgentRunFinal(
                    message=f"Found {len(files)} items in workspace: "
                    f"{', '.join(files[:10])}"
                    + (f" and {len(files) - 10} more" if len(files) > 10 else "")
                )
            except Exception as e:
                logger.error(f"Error listing files: {e}")
                return AgentRunFinal(
                    message=f"Could not list files: {str(e)}"
                )

        else:
            # Default response for MVP
            return AgentRunFinal(
                message=f"Received request: {request.prompt}. "
                f"(MVP mode - no LLM integration yet. "
                f"Try prompts with 'status', 'list', or 'delete' to see tool execution.)"
            )

    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(status_code=400, detail=str(e)) from e
    except PermissionError as e:
        logger.error(f"Permission error: {e}")
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:
        logger.exception("Unexpected error in run_agent")
        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {str(e)}",
        ) from e


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
