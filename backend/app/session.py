"""
In-memory session management for the coding agent.

This module provides thread-safe session storage for managing agent sessions,
including tracking pending approvals, completed tool calls, and session state.
"""

from __future__ import annotations

import logging
from datetime import datetime
from threading import Lock
from typing import Any

import attr
from pydantic import ValidationError

from backend.app.planning import Plan
from backend.app.schemas import JsonDict

logger = logging.getLogger(__name__)


@attr.define
class Session:
    """
    Session data for a coding agent session.

    Attributes:
        session_id: Unique identifier for the session
        workspace_root: Root directory for the workspace
        created_at: Timestamp when session was created
        last_activity: Timestamp of last activity in this session
        pending_approvals: Tool requests pending approval (tool_call_id -> request data)
        completed_tool_calls: Tool call IDs that have been executed
        state: Current session state
        plans: Dictionary of plan_id -> Plan for this session
        active_plan_id: Currently active plan ID (if any)
    """

    session_id: str
    workspace_root: str
    created_at: datetime
    last_activity: datetime
    pending_approvals: JsonDict = attr.field(factory=dict)
    completed_tool_calls: set[str] = attr.field(factory=set)
    state: str = attr.field(default="active")
    plans: JsonDict = attr.field(factory=dict)
    active_plan_id: str | None = attr.field(default=None)

    @state.validator
    def _validate_state(self, attribute: attr.Attribute[str], value: str) -> None:
        """Validate that state is one of the allowed values."""
        allowed_states = {"active", "waiting_approval", "completed", "planning", "executing_plan"}
        if value not in allowed_states:
            raise ValueError(f"Invalid state '{value}'. Must be one of {allowed_states}")


@attr.define
class SessionStore:
    """
    Thread-safe in-memory storage for agent sessions.

    This class provides a thread-safe singleton store for managing multiple
    concurrent agent sessions with locking for all operations.

    Note:
        MVP Limitation: Sessions accumulate indefinitely in memory. For production,
        implement one of:
        - Background task that removes sessions inactive for > N hours
        - LRU cache with size limits using cachetools.LRUCache
        - Explicit TTL per session with automatic expiry
        The `last_activity` timestamp is tracked to support future cleanup implementation.
    """

    _sessions: dict[str, Session] = attr.field(factory=dict, init=False)
    _lock: Lock = attr.field(factory=Lock, init=False)

    def get_or_create(self, session_id: str, workspace_root: str) -> Session:
        """
        Get existing session or create a new one.

        Args:
            session_id: Unique session identifier
            workspace_root: Root directory for the workspace

        Returns:
            Session instance (existing or newly created)
        """
        with self._lock:
            if session_id in self._sessions:
                session = self._sessions[session_id]
                session.last_activity = datetime.now()
                logger.info(f"Retrieved existing session: {session_id}")
                return session

            # Create new session
            now = datetime.now()
            session = Session(
                session_id=session_id,
                workspace_root=workspace_root,
                created_at=now,
                last_activity=now,
                pending_approvals={},
                completed_tool_calls=set(),
                state="active",
            )
            self._sessions[session_id] = session
            logger.info(f"Created new session: {session_id} with workspace: {workspace_root}")
            return session

    def get(self, session_id: str) -> Session | None:
        """
        Get session by ID.

        Args:
            session_id: Session identifier

        Returns:
            Session instance or None if not found
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.last_activity = datetime.now()
                logger.debug(f"Retrieved session: {session_id}")
            else:
                logger.debug(f"Session not found: {session_id}")
            return session

    def update(self, session: Session) -> None:
        """
        Update session data.

        Args:
            session: Session instance with updated data
        """
        with self._lock:
            if session.session_id not in self._sessions:
                logger.warning(f"Attempted to update non-existent session: {session.session_id}")
                return

            session.last_activity = datetime.now()
            self._sessions[session.session_id] = session
            logger.debug(f"Updated session: {session.session_id} (state: {session.state})")

    def add_pending_approval(self, session_id: str, tool_call_id: str, request: dict) -> None:
        """
        Add a pending approval request to the session.

        Args:
            session_id: Session identifier
            tool_call_id: Unique identifier for the tool call
            request: Tool request data pending approval

        Raises:
            ValueError: If session does not exist
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            session.pending_approvals[tool_call_id] = request
            session.last_activity = datetime.now()
            session.state = "waiting_approval"
            logger.info(f"Added pending approval for session {session_id}: {tool_call_id}")

    def resolve_approval(self, session_id: str, tool_call_id: str, result: Any) -> None:
        """
        Resolve a pending approval request.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to resolve
            result: Result of the approval (approval decision or execution result)

        Raises:
            ValueError: If session or pending approval does not exist
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            if tool_call_id not in session.pending_approvals:
                logger.warning(
                    f"Tool call {tool_call_id} not in pending approvals for session {session_id}"
                )
                return

            # Remove from pending approvals
            del session.pending_approvals[tool_call_id]
            session.last_activity = datetime.now()

            # Update state if no more pending approvals
            if not session.pending_approvals:
                session.state = "active"

            logger.info(f"Resolved approval for session {session_id}: {tool_call_id}")

    def mark_tool_completed(self, session_id: str, tool_call_id: str) -> None:
        """
        Mark a tool call as completed.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to mark as completed

        Raises:
            ValueError: If session does not exist
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            session.completed_tool_calls.add(tool_call_id)
            session.last_activity = datetime.now()
            logger.debug(f"Marked tool call as completed in session {session_id}: {tool_call_id}")

    def is_tool_completed(self, session_id: str, tool_call_id: str) -> bool:
        """
        Check if a tool call has been completed.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to check

        Returns:
            True if tool call has been completed, False otherwise
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(f"Session not found: {session_id}")
                return False

            return tool_call_id in session.completed_tool_calls

    def clear_session(self, session_id: str) -> None:
        """
        Clear a session and all its data.

        Args:
            session_id: Session identifier to clear
        """
        with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                logger.info(f"Cleared session: {session_id}")
            else:
                logger.debug(f"Session not found for clearing: {session_id}")

    def list_sessions(self) -> list[str]:
        """
        List all active session IDs.

        Returns:
            List of session IDs
        """
        with self._lock:
            session_ids = list(self._sessions.keys())
            logger.debug(f"Listed {len(session_ids)} active sessions")
            return session_ids

    def get_session_count(self) -> int:
        """
        Get the total number of active sessions.

        Returns:
            Number of active sessions
        """
        with self._lock:
            return len(self._sessions)

    # Plan management methods

    def _validate_and_check_plan_id(self, plan_id: str, plan_data: JsonDict) -> Plan:
        """
        Validate plan data and check plan_id consistency.

        Args:
            plan_id: Expected plan identifier
            plan_data: Plan data as dictionary

        Returns:
            Validated Plan object

        Raises:
            ValueError: If plan_data is invalid or plan_id doesn't match
        """
        try:
            validated_plan = Plan.model_validate(plan_data)
        except ValidationError as e:
            # Preserve structured validation error details for better debuggability
            error_details = "; ".join(
                f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in e.errors()
            )
            raise ValueError(f"Invalid plan data: {error_details}") from e

        if validated_plan.plan_id != plan_id:
            raise ValueError(
                f"plan_id mismatch: parameter '{plan_id}' != data '{validated_plan.plan_id}'"
            )

        return validated_plan

    def store_plan(self, session_id: str, plan_id: str, plan_data: JsonDict) -> None:
        """
        Store a plan in the session with validation.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier
            plan_data: Plan data as dictionary (will be validated against Plan schema)

        Raises:
            ValueError: If session does not exist or plan_data is invalid
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            validated_plan = self._validate_and_check_plan_id(plan_id, plan_data)

            session.plans[plan_id] = validated_plan
            session.last_activity = datetime.now()
            logger.info(f"Stored plan {plan_id} in session {session_id}")

    def get_plan(self, session_id: str, plan_id: str) -> JsonDict | None:
        """
        Get a plan from the session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier

        Returns:
            Plan data as dictionary or None if not found
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(f"Session not found: {session_id}")
                return None

            plan = session.plans.get(plan_id)
            if not plan:
                logger.debug(f"Plan not found: {plan_id} in session {session_id}")
                return None

            session.last_activity = datetime.now()

            # Normalize to dictionary for API compatibility and type consistency
            if isinstance(plan, Plan):
                return plan.model_dump()

            if isinstance(plan, dict):
                return plan

            logger.warning(
                "Unexpected plan type %s for plan_id %s in session %s; returning None",
                type(plan),
                plan_id,
                session_id,
            )
            return None

    def update_plan(self, session_id: str, plan_id: str, plan_data: JsonDict) -> bool:
        """
        Update a plan in the session with validation.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier
            plan_data: Updated plan data (will be validated against Plan schema)

        Returns:
            True if plan was found and updated, False otherwise

        Raises:
            ValueError: If plan_data is invalid
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(f"Session not found: {session_id}")
                return False

            if plan_id not in session.plans:
                logger.debug(f"Plan not found: {plan_id}")
                return False

            validated_plan = self._validate_and_check_plan_id(plan_id, plan_data)

            session.plans[plan_id] = validated_plan
            session.last_activity = datetime.now()
            logger.debug(f"Updated plan {plan_id} in session {session_id}")
            return True

    def list_plans(self, session_id: str) -> list[str]:
        """
        List all plan IDs in a session.

        Args:
            session_id: Session identifier

        Returns:
            List of plan IDs
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return []

            return list(session.plans.keys())

    def delete_plan(self, session_id: str, plan_id: str) -> bool:
        """
        Delete a plan from the session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier

        Returns:
            True if plan was found and deleted, False otherwise
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            if plan_id not in session.plans:
                return False

            del session.plans[plan_id]
            session.last_activity = datetime.now()

            # Clear active plan if it was deleted and update session state
            if session.active_plan_id == plan_id:
                session.active_plan_id = None
                if session.pending_approvals:
                    session.state = "waiting_approval"
                else:
                    session.state = "active"

            logger.info(f"Deleted plan {plan_id} from session {session_id}")
            return True

    def set_active_plan(self, session_id: str, plan_id: str | None) -> bool:
        """
        Set the active plan for a session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier to set as active, or None to clear

        Returns:
            True if session was found and updated, False otherwise
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            if plan_id is not None and plan_id not in session.plans:
                logger.warning(f"Plan {plan_id} not found in session {session_id}")
                return False

            session.active_plan_id = plan_id
            session.last_activity = datetime.now()

            if plan_id:
                session.state = "executing_plan"
            else:
                session.state = "active"

            logger.debug(f"Set active plan to {plan_id} in session {session_id}")
            return True

    def get_active_plan(self, session_id: str) -> JsonDict | None:
        """
        Get the active plan for a session.

        Args:
            session_id: Session identifier

        Returns:
            Active plan data or None if no active plan
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or not session.active_plan_id:
                return None

            plan = session.plans.get(session.active_plan_id)
            if plan is None:
                return None

            # Return as dictionary for API compatibility
            if isinstance(plan, Plan):
                return plan.model_dump()

            if isinstance(plan, dict):
                return plan

            logger.warning(
                "Unexpected plan type %s for active plan %s in session %s",
                type(plan),
                session.active_plan_id,
                session_id,
            )
            return None
            return None


# Global singleton instance
_session_store: SessionStore | None = None
_store_lock = Lock()


def get_session_store() -> SessionStore:
    """
    Get the global singleton SessionStore instance.

    Returns:
        Singleton SessionStore instance
    """
    global _session_store

    # Fast path without lock for existing store
    if _session_store is not None:
        return _session_store

    # Acquire lock for initialization
    with _store_lock:
        # Double-check after acquiring lock
        if _session_store is None:
            _session_store = SessionStore()
            logger.info("Initialized global SessionStore singleton")

        return _session_store


def reset_session_store() -> None:
    """
    Reset the global session store (primarily for testing).

    Warning:
        This will clear all sessions and reset the singleton.
        Should only be used in test environments.
    """
    global _session_store

    with _store_lock:
        _session_store = None
        logger.warning("Reset global SessionStore singleton")
