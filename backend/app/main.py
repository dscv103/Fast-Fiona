"""
FastAPI Application Entry Point.

This module defines the FastAPI application with tool execution and HITL flow support.
Includes CodePlan-style repository-level planning capabilities.
"""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from glom import glom

from backend.app.deps import CodingDependencies
from backend.app.planning import Plan, PlanStatus, PlanStep, StepAction, plan_to_dict, step_to_dict
from backend.app.schemas import (
    AgentRunDeferred,
    AgentRunFinal,
    AgentRunPlan,
    AgentRunRequest,
    DeferredToolRequest,
    DeferredToolResult,
    ExecutionMode,
    JsonDict,
    JsonList,
    PlanStatusEnum,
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
    description="AI-assisted coding workspace backend with HITL and planning support",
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
async def health() -> JsonDict:
    """Detailed health check with component status."""
    session_store = await get_session_store()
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
            "active": await session_store.get_session_count(),
        },
    }


async def execute_tool_call(
    tool_name: str,
    args: JsonDict,
    deps: CodingDependencies,
    session_id: str,
) -> JsonDict:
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
    logger.info(
        "Executing tool",
        extra={
            "session_id": session_id,
            "tool_name": tool_name,
            "arg_keys": list(args.keys()),
        },
    )

    # Filesystem tools
    if tool_name == "read_file":
        content = await fs.read_file(deps, args["path"])
        return {"success": True, "content": content}

    elif tool_name == "write_file":
        result = await fs.write_file(
            deps,
            args["path"],
            args["content"],
            glom(args, "reason", default="No reason provided"),
        )
        return {"success": True, "message": result}

    elif tool_name == "list_files":
        files = await fs.list_files(deps, glom(args, "directory", default="."))
        return {"success": True, "files": files}

    elif tool_name == "apply_patch":
        result = await fs.apply_patch(
            deps,
            args["path"],
            args["patch"],
            glom(args, "reason", default="No reason provided"),
        )
        return {"success": True, "message": result}

    elif tool_name == "search_files":
        matches = await fs.search_files(
            deps,
            args["pattern"],
            glom(args, "directory", default="."),
            glom(args, "file_glob", default="**/*"),
            glom(args, "max_matches", default=deps.config.max_search_matches),
        )
        return {"success": True, "matches": matches}

    # Git tools
    elif tool_name == "git_status":
        status = await git.git_status(deps, glom(args, "cwd", default="."))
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
            glom(args, "cwd", default="."),
            glom(args, "ref1", default=None),
            glom(args, "ref2", default=None),
            glom(args, "file_path", default=None),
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
            glom(args, "timeout_sec", default=deps.config.default_shell_timeout_sec),
            glom(args, "cwd", default="."),
            glom(args, "allow_network", default=False),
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
    deferred_results: JsonDict,
    deps: CodingDependencies,
) -> JsonDict:
    """
    Process deferred results from user approval.

    Args:
        session_id: Current session ID
        deferred_results: Map of tool_call_id to DeferredToolResult
        deps: Workspace dependencies

    Returns:
        Dictionary with processed results and any new pending approvals
    """
    session_store = await get_session_store()
    session = await session_store.get(session_id)

    if not session:
        raise ValueError(f"Session not found: {session_id}")

    processed_results: JsonDict = {}
    new_pending: dict[str, DeferredToolRequest] = {}

    for tool_call_id, result_data in deferred_results.items():
        # Parse the result
        result = DeferredToolResult(**result_data)

        logger.info(
            "Processing deferred result",
            extra={
                "session_id": session_id,
                "operation": "process_deferred_result",
                "tool_call_id": tool_call_id,
                "approved": result.approved,
            },
        )

        # Check if this tool call was already completed
        if await session_store.is_tool_completed(session_id, result.tool_call_id):
            logger.info(
                "Tool call already completed, skipping",
                extra={
                    "session_id": session_id,
                    "operation": "process_deferred_result",
                    "tool_call_id": result.tool_call_id,
                    "reason": "already_completed",
                },
            )
            processed_results[tool_call_id] = {
                "skipped": True,
                "reason": "Already completed",
            }
            continue

        # Get the original pending approval (use .get() to avoid race condition)
        pending_request = session.pending_approvals.get(tool_call_id)
        if pending_request is None:
            logger.warning(
                "Tool call not in pending approvals",
                extra={
                    "session_id": session_id,
                    "operation": "process_deferred_result",
                    "tool_call_id": tool_call_id,
                    "reason": "not_found_or_resolved_concurrently",
                },
            )
            processed_results[tool_call_id] = {
                "error": "Tool call not found in pending approvals",
            }
            continue

        if result.approved:
            try:
                # Mark as completed BEFORE execution to prevent double-execution
                # if request times out and client retries
                await session_store.mark_tool_completed(session_id, tool_call_id)

                # Execute the approved tool call
                execution_result = await execute_tool_call(
                    pending_request["tool_name"],
                    pending_request["arguments"],
                    deps,
                    session_id,
                )

                processed_results[tool_call_id] = execution_result

                # Resolve approval after successful execution
                await session_store.resolve_approval(session_id, tool_call_id, execution_result)

            except Exception as e:
                logger.error(
                    "Error executing approved tool call",
                    extra={
                        "session_id": session_id,
                        "operation": "execute_approved_tool",
                        "tool_call_id": tool_call_id,
                        "error": str(e),
                    },
                )
                processed_results[tool_call_id] = {
                    "success": False,
                    "error": str(e),
                }
                # Still resolve the approval (tool is already marked completed)
                await session_store.resolve_approval(session_id, tool_call_id, None)
        else:
            # User rejected the tool call - mark completed to prevent retry
            await session_store.mark_tool_completed(session_id, tool_call_id)
            processed_results[tool_call_id] = {
                "success": False,
                "rejected": True,
                "message": "User rejected the action",
            }
            # Resolve the approval
            await session_store.resolve_approval(session_id, tool_call_id, None)

    return {
        "processed_results": processed_results,
        "new_pending": new_pending,
    }


@app.post("/api/agent/run")
async def run_agent(
    request: AgentRunRequest,
) -> AgentRunFinal | AgentRunDeferred | AgentRunPlan:
    """
    Run the coding agent with HITL support and optional planning mode.

    The `mode` parameter controls the execution:
    - `execute` (default): Normal execution without planning
    - `plan_only`: Generate a plan without executing
    - `plan_and_execute`: Generate and execute the plan

    Args:
        request: Agent run request with prompt, workspace info, mode, and optional deferred results

    Returns:
        Final result, deferred response requiring approval, or plan response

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
        session_store = await get_session_store()
        await session_store.get_or_create(
            request.session_id,
            str(workspace_root),
        )

        logger.info(
            "Processing request",
            extra={
                "session_id": request.session_id,
                "operation": "run_agent",
                "workspace_root": str(workspace_root),
                "mode": str(request.mode),
            },
        )

        # Handle deferred results if provided (takes precedence over plan modes)
        if request.deferred_results:
            logger.info(
                "Processing deferred results",
                extra={
                    "session_id": request.session_id,
                    "operation": "run_agent",
                    "deferred_count": len(request.deferred_results),
                },
            )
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

            # All deferred results processed
            # If we're in plan mode, continue with plan execution
            if request.mode in {ExecutionMode.plan_only, ExecutionMode.plan_and_execute}:
                # After processing approvals, continue plan execution
                return await handle_plan_request(request, deps)

            # Return final response for non-plan mode
            return AgentRunFinal(
                message=f"Processed {len(request.deferred_results)} actions. "
                f"Results: {deferred_data['processed_results']}"
            )

        # Handle plan-only or plan-and-execute modes
        if request.mode in {ExecutionMode.plan_only, ExecutionMode.plan_and_execute}:
            return await handle_plan_request(request, deps)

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
            await session_store.add_pending_approval(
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
                logger.error(
                    "Error executing git status",
                    extra={
                        "session_id": request.session_id,
                        "operation": "run_agent",
                        "tool_name": "git_status",
                        "error": str(e),
                    },
                )
                return AgentRunFinal(message=f"Could not get git status: {str(e)}")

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
                logger.error(
                    "Error listing files",
                    extra={
                        "session_id": request.session_id,
                        "operation": "run_agent",
                        "tool_name": "list_files",
                        "error": str(e),
                    },
                )
                return AgentRunFinal(message=f"Could not list files: {str(e)}")

        else:
            # Default response for MVP
            return AgentRunFinal(
                message=f"Received request: {request.prompt}. "
                f"(MVP mode - no LLM integration yet. "
                f"Try prompts with 'status', 'list', or 'delete' to see tool execution. "
                f"Use mode='plan_only' or mode='plan_and_execute' for planning features.)"
            )

    except HTTPException:
        raise
    except ValueError as e:
        logger.error(
            "Validation error",
            extra={
                "session_id": request.session_id,
                "operation": "run_agent",
                "error": str(e),
            },
        )
        raise HTTPException(status_code=400, detail=str(e)) from e
    except PermissionError as e:
        logger.error(
            "Permission error",
            extra={
                "session_id": request.session_id,
                "operation": "run_agent",
                "error": str(e),
            },
        )
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:
        logger.exception(
            "Unexpected error in run_agent",
            extra={
                "session_id": request.session_id,
                "operation": "run_agent",
            },
        )
        raise HTTPException(
            status_code=500,
            detail=f"Agent execution failed: {str(e)}",
        ) from e


async def handle_plan_request(
    request: AgentRunRequest, deps: CodingDependencies
) -> AgentRunPlan | AgentRunFinal | AgentRunDeferred:
    """
    Handle plan generation and execution requests.

    Args:
        request: Agent run request with planning mode
        deps: Workspace dependencies

    Returns:
        Plan response, final result, or deferred response
    """
    session_store = await get_session_store()
    plan_id = request.plan_id or f"plan_{uuid4().hex[:8]}"

    # Check if continuing an existing plan
    if request.plan_id:
        existing_plan_data = await session_store.get_plan(request.session_id, request.plan_id)
        if existing_plan_data:
            plan = Plan(**existing_plan_data)
            logger.info(
                "Continuing existing plan",
                extra={
                    "session_id": request.session_id,
                    "operation": "handle_plan_request",
                    "plan_id": plan_id,
                },
            )
        else:
            raise HTTPException(
                status_code=404,
                detail=f"Plan not found: {request.plan_id}",
            )
    else:
        # Generate a new plan based on the prompt
        plan = await generate_plan(request.prompt, plan_id, request.session_id, deps)

        # Store the plan in the session
        await session_store.store_plan(
            request.session_id,
            plan_id,
            plan_to_dict(plan),
        )
        logger.info(
            "Generated and stored new plan",
            extra={
                "session_id": request.session_id,
                "operation": "handle_plan_request",
                "plan_id": plan_id,
                "step_count": len(plan.steps),
            },
        )

    # For plan_only mode, return the plan without executing
    if request.mode == ExecutionMode.plan_only:
        return AgentRunPlan(
            plan_id=plan.plan_id,
            title=plan.title,
            description=plan.description,
            steps=[step_to_dict(step) for step in plan.steps],
            status=PlanStatusEnum(plan.status.value),
            message=f"Plan generated with {len(plan.steps)} steps. "
            f"Use mode='plan_and_execute' to execute.",
        )

    # For plan_and_execute mode, execute steps
    if request.mode == ExecutionMode.plan_and_execute:
        # Set as active plan
        await session_store.set_active_plan(request.session_id, plan_id)
        plan.mark_started()

        # Execute steps until completion, failure, or approval needed
        result = await execute_plan_steps(plan, deps, request.session_id)

        # Update stored plan
        await session_store.update_plan(
            request.session_id,
            plan_id,
            plan_to_dict(plan),
        )

        # Check if approval is needed
        if result.get("requires_approval"):
            step = result.get("pending_step")
            if step:
                tool_call_id = f"plan_step_{step.step_id}"

                # Map the high-level plan step into a concrete tool call that
                # the tool execution layer understands. We avoid passing the
                # StepAction enum value directly, and instead choose between
                # "write_file" and "execute_shell" with the correct argument keys.
                if getattr(step, "command", None):
                    deferred_tool_name = "execute_shell"
                    deferred_arguments: JsonDict = {"command": step.command}
                elif getattr(step, "file_path", None) is not None:
                    deferred_tool_name = "write_file"
                    deferred_arguments = {
                        "path": step.file_path,
                        "content": step.content or "",
                        "reason": step.description,
                    }
                else:
                    # Fallback to a no-op shell command if no actionable data
                    # is present. This keeps the structure valid; the approval
                    # handler can still rely on plan_id/step_id to run the step.
                    deferred_tool_name = "execute_shell"
                    deferred_arguments = {"command": "echo 'No-op step'"}

                deferred_request = DeferredToolRequest(
                    tool_call_id=tool_call_id,
                    tool_name=deferred_tool_name,
                    arguments=deferred_arguments,
                    reason=step.description,
                )
                await session_store.add_pending_approval(
                    request.session_id,
                    tool_call_id,
                    {
                        "tool_name": deferred_request.tool_name,
                        "arguments": deferred_request.arguments,
                        "reason": deferred_request.reason,
                        "plan_id": plan_id,
                        "step_id": step.step_id,
                    },
                )
                return AgentRunDeferred(
                    deferred_requests={tool_call_id: deferred_request},
                    message=f"Step '{step.description}' requires approval",
                )

        # Return plan status
        progress = plan.get_progress()

        # Clear active plan if plan has finished (completed or failed)
        if plan.status in {PlanStatus.completed, PlanStatus.failed}:
            await session_store.set_active_plan(request.session_id, None)

        return AgentRunPlan(
            plan_id=plan.plan_id,
            title=plan.title,
            description=plan.description,
            steps=[step_to_dict(step) for step in plan.steps],
            status=PlanStatusEnum(plan.status.value),
            message=f"Plan execution: {progress['completed']}/{progress['total']} steps completed, "
            f"{progress['failed']} failed, {progress['pending']} pending",
        )

    # Should not reach here
    return AgentRunFinal(message="Unknown plan mode")


async def generate_plan(
    prompt: str, plan_id: str, session_id: str, deps: CodingDependencies
) -> Plan:
    """
    Generate a plan from a natural language prompt.

    This is an MVP implementation that creates a simple plan based on
    keyword matching. In production, this would use an LLM to generate
    appropriate steps.

    Args:
        prompt: Natural language description of what to accomplish
        plan_id: Unique identifier for the plan
        session_id: Session identifier
        deps: Workspace dependencies

    Returns:
        Generated Plan instance
    """
    steps: list[PlanStep] = []
    prompt_lower = prompt.lower()

    # MVP: Generate steps based on keywords in the prompt
    # In production, this would call an LLM

    if "test" in prompt_lower or "pytest" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.run_tests,
                description="Run pytest to verify tests pass",
                command="pytest -v",
                expected_exit_code=0,
            )
        )

    if "lint" in prompt_lower or "ruff" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.run_linter,
                description="Run ruff to check code style",
                command="ruff check .",
                expected_exit_code=0,
                stop_on_failure=False,  # Linter failures shouldn't block
            )
        )

    if "mypy" in prompt_lower or "type" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.run_linter,
                description="Run mypy for type checking",
                command="mypy --ignore-missing-imports .",
                expected_exit_code=0,
                stop_on_failure=False,
            )
        )

    if "create" in prompt_lower or "add" in prompt_lower:
        # Extract potential file path from prompt
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.create_file,
                description="Create new file (path to be determined)",
                file_path="new_file.py",
                content="# New file placeholder\n",
                requires_approval=True,
            )
        )

    if "modify" in prompt_lower or "update" in prompt_lower or "fix" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.modify_file,
                description="Modify existing file (details to be determined)",
                requires_approval=True,
            )
        )

    if "delete" in prompt_lower or "remove" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.delete_file,
                description="Delete file (requires approval)",
                requires_approval=True,
            )
        )

    if "git" in prompt_lower or "status" in prompt_lower or "diff" in prompt_lower:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.git_operation,
                description="Check git status",
                command="git status",
            )
        )

    # Always add a validation step at the end
    if steps:
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.validate,
                description="Validate all changes are complete",
                validation="All previous steps completed successfully",
            )
        )
    else:
        # Default step if no keywords matched
        steps.append(
            PlanStep(
                step_id=f"step_{uuid4().hex[:6]}",
                action=StepAction.validate,
                description="Analyze request and determine next steps",
                validation="Request analyzed",
            )
        )

    # Create the plan
    title = prompt[:50] + ("..." if len(prompt) > 50 else "")
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title=title,
        description=f"Plan generated from: {prompt}",
        steps=steps,
    )

    return plan


async def execute_plan_steps(plan: Plan, deps: CodingDependencies, session_id: str) -> JsonDict:
    """
    Execute plan steps until completion, failure, or approval needed.

    Args:
        plan: Plan to execute
        deps: Workspace dependencies
        session_id: Session identifier

    Returns:
        Dictionary with execution results and status
    """
    results: JsonList = []

    while plan.can_proceed():
        step = plan.get_current_step()
        if step is None:
            break

        # Check if step requires approval
        if step.requires_approval and step.status == PlanStatus.pending:
            # Mark step as blocked awaiting approval so subsequent calls
            # know this step is pending user action
            step.mark_blocked("Awaiting approval")
            return {
                "requires_approval": True,
                "pending_step": step,
                "results": results,
            }

        # Mark step as started
        step.mark_started()

        try:
            # Execute the step based on action type
            result = await execute_single_step(step, deps, session_id)
            step.mark_completed(result)
            results.append(
                {
                    "step_id": step.step_id,
                    "status": "completed",
                    "result": result,
                }
            )

        except Exception as e:
            error_msg = str(e)
            step.mark_failed(error_msg)
            results.append(
                {
                    "step_id": step.step_id,
                    "status": "failed",
                    "error": error_msg,
                }
            )

            # Check if we should stop on failure
            if step.stop_on_failure:
                plan.mark_failed(f"Step {step.step_id} failed: {error_msg}")
                break

        # Advance to next step
        plan.advance_to_next_step()

    # Check if plan is complete
    if plan.is_complete():
        if plan.get_failed_steps():
            plan.mark_failed("Some steps failed")
        else:
            plan.mark_completed()

    return {
        "requires_approval": False,
        "pending_step": None,
        "results": results,
    }


async def execute_single_step(step: PlanStep, deps: CodingDependencies, session_id: str) -> str:
    """
    Execute a single plan step.

    Args:
        step: Step to execute
        deps: Workspace dependencies
        session_id: Session identifier

    Returns:
        Result message

    Raises:
        Exception: If step execution fails
    """
    if step.action == StepAction.run_tests:
        result = await shell.execute_shell(
            deps,
            step.command or "pytest -v",
            timeout_sec=300,
            cwd=".",
            allow_network=False,
        )
        if result.exit_code != step.expected_exit_code:
            raise RuntimeError(f"Tests failed with exit code {result.exit_code}: {result.stderr}")
        return f"Tests passed: {result.stdout[:500]}"

    elif step.action == StepAction.run_linter:
        result = await shell.execute_shell(
            deps,
            step.command or "ruff check .",
            timeout_sec=120,
            cwd=".",
            allow_network=False,
        )
        if result.exit_code != step.expected_exit_code:
            # Linter failed - check if we should raise based on stop_on_failure
            if step.stop_on_failure:
                raise RuntimeError(
                    f"Linter failed with exit code {result.exit_code}: {result.stdout[:500]}"
                )
            # If stop_on_failure is False, report issues but don't fail
            return f"Linter issues found (non-blocking): {result.stdout[:500]}"
        return f"Linter passed: {result.stdout[:200]}"

    elif step.action == StepAction.run_command:
        if not step.command:
            raise ValueError("Command step requires a command")
        result = await shell.execute_shell(
            deps,
            step.command,
            timeout_sec=300,
            cwd=".",
            allow_network=False,
        )
        if result.exit_code != step.expected_exit_code:
            raise RuntimeError(f"Command failed with exit code {result.exit_code}: {result.stderr}")
        return f"Command completed: {result.stdout[:500]}"

    elif step.action == StepAction.create_file:
        if not step.file_path:
            raise ValueError("Create file step requires a file path")
        content = step.content or ""
        await fs.write_file(deps, step.file_path, content, step.description)
        return f"Created file: {step.file_path}"

    elif step.action == StepAction.modify_file:
        if not step.file_path:
            raise ValueError("Modify file step requires a file path")
        if step.content:
            await fs.write_file(deps, step.file_path, step.content, step.description)
            return f"Modified file: {step.file_path}"
        return "Modify step requires content (skipped)"

    elif step.action == StepAction.delete_file:
        if not step.file_path:
            raise ValueError("Delete file step requires a file path")
        # Resolve the file path within the workspace to prevent path traversal
        resolved_path = deps.resolve_safe_path(step.file_path)
        try:
            resolved_path.unlink()
        except FileNotFoundError as exc:
            raise RuntimeError(f"Delete failed: file not found: {step.file_path}") from exc
        except OSError as exc:
            raise RuntimeError(f"Delete failed: {exc}") from exc
        return f"Deleted file: {step.file_path}"

    elif step.action == StepAction.git_operation:
        if step.command and step.command.startswith("git"):
            result = await shell.execute_shell(
                deps,
                step.command,
                timeout_sec=60,
                cwd=".",
                allow_network=False,
            )
            return f"Git operation completed: {result.stdout[:500]}"
        else:
            status = await git.git_status(deps, ".")
            return f"Git status: {len(status.staged)} staged, {len(status.changed)} changed"

    elif step.action == StepAction.validate:
        # Validation steps always succeed
        return f"Validation complete: {step.validation or 'OK'}"

    else:
        return f"Unknown action type: {step.action}"


@app.get("/api/plan/{session_id}")
async def list_plans(session_id: str) -> JsonDict:
    """
    List all plans for a session.

    Args:
        session_id: Session identifier

    Returns:
        Dictionary with plan IDs and their status
    """
    session_store = await get_session_store()
    plan_ids = await session_store.list_plans(session_id)

    plans_summary = []
    for plan_id in plan_ids:
        plan_data = await session_store.get_plan(session_id, plan_id)
        if plan_data:
            plans_summary.append(
                {
                    "plan_id": plan_id,
                    "title": plan_data.get("title", "Untitled"),
                    "status": plan_data.get("status", "unknown"),
                    "steps_count": len(plan_data.get("steps", [])),
                }
            )

    return {
        "session_id": session_id,
        "plans": plans_summary,
        "count": len(plans_summary),
    }


@app.get("/api/plan/{session_id}/{plan_id}")
async def get_plan(session_id: str, plan_id: str) -> JsonDict:
    """
    Get a specific plan by ID.

    Args:
        session_id: Session identifier
        plan_id: Plan identifier

    Returns:
        Plan data

    Raises:
        HTTPException: If plan not found
    """
    session_store = await get_session_store()
    plan_data = await session_store.get_plan(session_id, plan_id)

    if not plan_data:
        raise HTTPException(
            status_code=404,
            detail=f"Plan not found: {plan_id}",
        )

    return plan_data


@app.delete("/api/plan/{session_id}/{plan_id}")
async def delete_plan(session_id: str, plan_id: str) -> dict[str, str]:
    """
    Delete a plan.

    Args:
        session_id: Session identifier
        plan_id: Plan identifier

    Returns:
        Success message

    Raises:
        HTTPException: If plan not found
    """
    session_store = await get_session_store()
    if not await session_store.delete_plan(session_id, plan_id):
        raise HTTPException(
            status_code=404,
            detail=f"Plan not found: {plan_id}",
        )

    return {"message": f"Plan {plan_id} deleted"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
