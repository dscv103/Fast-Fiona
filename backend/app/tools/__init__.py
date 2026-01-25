"""Fast-Fiona Tools Package."""

from backend.app.tools.fs import (
    SearchMatch,
    apply_patch,
    list_files,
    read_file,
    search_files,
    write_file,
)
from backend.app.tools.git import (
    GitStatus,
    git_diff,
    git_status,
)
from backend.app.tools.shell import (
    ShellResult,
    execute_shell,
    is_command_allowed,
    requires_approval,
)

__all__ = [
    # fs tools
    "read_file",
    "write_file",
    "list_files",
    "apply_patch",
    "search_files",
    "SearchMatch",
    # git tools
    "git_status",
    "git_diff",
    "GitStatus",
    # shell tools
    "execute_shell",
    "is_command_allowed",
    "requires_approval",
    "ShellResult",
]
