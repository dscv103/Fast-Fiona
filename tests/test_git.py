"""Tests for git tools."""

from __future__ import annotations

import pytest
from faker import Faker

from backend.app.deps import CodingDependencies
from backend.app.tools import fs, git
from backend.app.tools.git import _parse_porcelain_status

fake = Faker()


# Tests for _parse_porcelain_status helper function


class TestParsePorcelainStatus:
    """Unit tests for _parse_porcelain_status helper function."""

    def test_parse_status_empty_output(self) -> None:
        """Test parsing empty output."""
        staged, changed, untracked = _parse_porcelain_status("")
        assert staged == []
        assert changed == []
        assert untracked == []

    def test_parse_status_whitespace_only(self) -> None:
        """Test parsing whitespace-only output."""
        staged, changed, untracked = _parse_porcelain_status("   \n\n  ")
        assert staged == []
        assert changed == []
        assert untracked == []

    def test_parse_status_modified_staged(self) -> None:
        """Test parsing staged modified file."""
        output = "M  modified_and_staged.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "modified_and_staged.py" in staged
        assert changed == []
        assert untracked == []

    def test_parse_status_modified_unstaged(self) -> None:
        """Test parsing unstaged modified file."""
        output = " M modified_not_staged.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert staged == []
        assert "modified_not_staged.py" in changed
        assert untracked == []

    def test_parse_status_modified_both(self) -> None:
        """Test parsing file modified in both index and worktree."""
        output = "MM modified_both.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "modified_both.py" in staged
        assert "modified_both.py" in changed
        assert untracked == []

    def test_parse_status_added_staged(self) -> None:
        """Test parsing staged added file."""
        output = "A  added.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "added.py" in staged
        assert changed == []
        assert untracked == []

    def test_parse_status_added_modified(self) -> None:
        """Test parsing added file with worktree modifications."""
        output = "AM added_then_modified.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "added_then_modified.py" in staged
        assert "added_then_modified.py" in changed
        assert untracked == []

    def test_parse_status_deleted_staged(self) -> None:
        """Test parsing staged deleted file."""
        output = "D  deleted.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "deleted.py" in staged
        assert changed == []
        assert untracked == []

    def test_parse_status_deleted_unstaged(self) -> None:
        """Test parsing unstaged deleted file."""
        output = " D deleted_worktree.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert staged == []
        assert "deleted_worktree.py" in changed
        assert untracked == []

    def test_parse_status_untracked(self) -> None:
        """Test parsing untracked file."""
        output = "?? untracked.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert staged == []
        assert changed == []
        assert "untracked.py" in untracked

    def test_parse_status_untracked_directory(self) -> None:
        """Test parsing untracked directory."""
        output = "?? untracked_dir/"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert staged == []
        assert changed == []
        assert "untracked_dir/" in untracked

    def test_parse_status_renamed_file(self) -> None:
        """Test parsing renamed file uses new path."""
        output = "R  old.py -> new.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "new.py" in staged
        assert "old.py" not in staged
        assert changed == []
        assert untracked == []

    def test_parse_status_renamed_with_worktree_changes(self) -> None:
        """Test parsing renamed file with additional worktree changes."""
        output = "RM old.py -> new.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "new.py" in staged
        assert "new.py" in changed
        assert untracked == []

    def test_parse_status_copied_file(self) -> None:
        """Test parsing copied file uses copy path."""
        output = "C  original.py -> copy.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "copy.py" in staged
        assert "original.py" not in staged
        assert changed == []
        assert untracked == []

    def test_parse_status_multiple_files(self) -> None:
        """Test parsing multiple files."""
        output = "M  staged.py\n M changed.py\n?? untracked.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "staged.py" in staged
        assert "changed.py" in changed
        assert "untracked.py" in untracked

    def test_parse_status_file_with_spaces(self) -> None:
        """Test parsing file path with spaces."""
        output = "M  path with spaces/file name.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "path with spaces/file name.py" in staged

    def test_parse_status_file_with_arrow_in_name(self) -> None:
        """Test parsing non-rename file with arrow in filename."""
        # Only renamed/copied files should split on " -> "
        output = "M  not -> a -> rename.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "not -> a -> rename.py" in staged

    def test_parse_status_malformed_line_too_short(self) -> None:
        """Test that lines too short are skipped with warning."""
        # Line too short (less than 4 chars) - should be skipped
        output = "M\n M normal.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "normal.py" in changed
        assert len(staged) == 0  # Short line was skipped

    def test_parse_status_malformed_missing_space(self) -> None:
        """Test that missing space at position 2 raises ValueError."""
        # Missing space at position 2 (invalid format)
        output = "M_modified.py"
        with pytest.raises(ValueError, match="expected space at position 2"):
            _parse_porcelain_status(output)

    def test_parse_status_malformed_no_space_separator(self) -> None:
        """Test malformed line without proper format raises error."""
        output = "MMmodified.py"  # Missing space at position 2
        with pytest.raises(ValueError, match="expected space at position 2"):
            _parse_porcelain_status(output)

    def test_parse_status_unmerged_both_modified(self) -> None:
        """Test parsing unmerged file (both modified) is classified as changed."""
        output = "UU unmerged.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        # UU means both index and worktree have unmerged changes
        assert "unmerged.py" in staged
        assert "unmerged.py" in changed
        assert untracked == []

    def test_parse_status_blank_lines_ignored(self) -> None:
        """Test that blank lines between entries are ignored."""
        output = "M  file1.py\n\n M file2.py\n  \nM  file3.py"
        staged, changed, untracked = _parse_porcelain_status(output)
        assert "file1.py" in staged
        assert "file2.py" in changed
        assert "file3.py" in staged


@pytest.fixture
async def git_repo(coding_deps: CodingDependencies) -> CodingDependencies:
    """
    Initialize a git repository in the temporary workspace.

    Args:
        coding_deps: Coding dependencies with temp workspace

    Returns:
        CodingDependencies with initialized git repo
    """
    import anyio

    # Initialize git repo
    await anyio.run_process(
        ["git", "init"],
        cwd=coding_deps.workspace_root,
        check=True,
    )

    # Configure git user (required for commits)
    await anyio.run_process(
        ["git", "config", "user.name", "Test User"],
        cwd=coding_deps.workspace_root,
        check=True,
    )
    await anyio.run_process(
        ["git", "config", "user.email", "test@example.com"],
        cwd=coding_deps.workspace_root,
        check=True,
    )

    # Initial commit of existing files
    await anyio.run_process(
        ["git", "add", "."],
        cwd=coding_deps.workspace_root,
        check=True,
    )
    await anyio.run_process(
        ["git", "commit", "-m", "Initial commit"],
        cwd=coding_deps.workspace_root,
        check=True,
    )

    return coding_deps


# Tests for git_status function


@pytest.mark.anyio
async def test_git_status_clean_repo(git_repo: CodingDependencies) -> None:
    """Test git status on clean repository."""
    status = await git.git_status(git_repo)

    assert status.is_repository is True
    assert len(status.changed) == 0
    assert len(status.staged) == 0
    assert len(status.untracked) == 0
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_with_unstaged_changes(
    git_repo: CodingDependencies,
) -> None:
    """Test git status with unstaged changes."""
    # Modify an existing file directly (bypass file locking to avoid .lock files)
    readme_path = git_repo.workspace_root / "README.md"
    new_content = fake.text()
    readme_path.write_text(new_content)

    status = await git.git_status(git_repo)

    assert status.is_repository is True
    assert "README.md" in status.changed
    assert len(status.staged) == 0
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_with_staged_changes(
    git_repo: CodingDependencies,
) -> None:
    """Test git status with staged changes."""
    import anyio

    # Modify and stage a file (write directly to avoid lock files)
    readme_path = git_repo.workspace_root / "README.md"
    readme_path.write_text(fake.text())

    # Stage the change
    await anyio.run_process(
        ["git", "add", "README.md"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    status = await git.git_status(git_repo)

    assert status.is_repository is True
    assert "README.md" in status.staged
    assert len(status.changed) == 0
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_with_untracked_files(
    git_repo: CodingDependencies,
) -> None:
    """Test git status with untracked files."""
    # Create a new file (write directly to avoid lock files)
    new_file = f"untracked_{fake.uuid4()}.txt"
    (git_repo.workspace_root / new_file).write_text(fake.text())

    status = await git.git_status(git_repo)

    assert status.is_repository is True
    assert new_file in status.untracked
    assert len(status.changed) == 0
    assert len(status.staged) == 0
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_mixed_changes(git_repo: CodingDependencies) -> None:
    """Test git status with mixed changes (staged, unstaged, untracked)."""
    import anyio

    # Create staged change (modify and stage)
    readme_path = git_repo.workspace_root / "README.md"
    readme_path.write_text(fake.text())
    await anyio.run_process(
        ["git", "add", "README.md"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    # Create unstaged change
    main_path = git_repo.workspace_root / "src" / "main.py"
    main_path.write_text(fake.text())

    # Create untracked file
    new_file = f"untracked_{fake.uuid4()}.txt"
    (git_repo.workspace_root / new_file).write_text(fake.text())

    status = await git.git_status(git_repo)

    assert status.is_repository is True
    assert "README.md" in status.staged
    assert "src/main.py" in status.changed
    assert new_file in status.untracked
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_non_git_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test git status on non-git directory."""
    status = await git.git_status(coding_deps)

    assert status.is_repository is False
    assert len(status.changed) == 0
    assert len(status.staged) == 0
    assert len(status.untracked) == 0
    assert status.error is not None
    assert "not a git repository" in status.error.lower()


@pytest.mark.anyio
async def test_git_status_in_subdirectory(git_repo: CodingDependencies) -> None:
    """Test git status from subdirectory."""
    # Create change in subdirectory directly (bypass file locking)
    main_path = git_repo.workspace_root / "src" / "main.py"
    main_path.write_text(fake.text())

    # Get status from subdirectory
    status = await git.git_status(git_repo, cwd="src")

    assert status.is_repository is True
    assert "src/main.py" in status.changed
    assert status.error is None


@pytest.mark.anyio
async def test_git_status_invalid_directory(
    git_repo: CodingDependencies,
) -> None:
    """Test git status with invalid working directory."""
    status = await git.git_status(git_repo, cwd=fake.uuid4())

    assert status.is_repository is False
    assert status.error is not None
    assert "not a directory" in status.error


@pytest.mark.anyio
async def test_git_status_directory_is_file(
    git_repo: CodingDependencies,
) -> None:
    """Test git status when cwd is a file."""
    status = await git.git_status(git_repo, cwd="README.md")

    assert status.is_repository is False
    assert status.error is not None
    assert "not a directory" in status.error


@pytest.mark.anyio
async def test_git_status_outside_workspace(
    git_repo: CodingDependencies,
) -> None:
    """Test that git status outside workspace is rejected."""
    status = await git.git_status(git_repo, cwd="..")

    assert status.is_repository is False
    assert status.error is not None
    assert "outside workspace" in status.error.lower()


# Tests for git_status caching


@pytest.mark.anyio
async def test_git_status_caching(git_repo: CodingDependencies) -> None:
    """Test that git_status returns cached results for same workspace/cwd."""
    from unittest.mock import AsyncMock, patch

    # Clear cache before test
    git._git_status_cache.clear()

    # First call - cache miss (should call subprocess)
    result1 = await git.git_status(git_repo)

    # Patch anyio.run_process to track if it's called on second invocation
    with patch("backend.app.tools.git.anyio.run_process", new_callable=AsyncMock) as mock_proc:
        # Second call - should be cache hit (subprocess not called)
        result2 = await git.git_status(git_repo)

        # Subprocess should not have been called for cached result
        mock_proc.assert_not_called()

    # Results should be value-equal
    assert result1.is_repository == result2.is_repository
    assert result1.changed == result2.changed
    assert result1.staged == result2.staged
    assert result1.untracked == result2.untracked

    # Verify cache has an entry
    assert len(git._git_status_cache) > 0


@pytest.mark.anyio
async def test_git_status_cache_isolation_by_cwd(
    git_repo: CodingDependencies,
) -> None:
    """Test that cache is isolated by cwd parameter."""
    # Clear cache before test
    git._git_status_cache.clear()

    # Call with different cwd values
    result_root = await git.git_status(git_repo, cwd=".")
    result_src = await git.git_status(git_repo, cwd="src")

    # Both should succeed
    assert result_root.is_repository is True
    assert result_src.is_repository is True

    # Cache should have 2 entries (one for each cwd)
    assert len(git._git_status_cache) == 2


@pytest.mark.anyio
async def test_git_status_cache_isolation_by_workspace(
    coding_deps: CodingDependencies,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Test that cache is isolated by workspace_root."""
    import anyio

    # Clear cache before test
    git._git_status_cache.clear()

    # Create a second workspace with git repo
    workspace2 = tmp_path_factory.mktemp("workspace2")
    (workspace2 / "README.md").write_text("# Second workspace")
    await anyio.run_process(["git", "init"], cwd=workspace2, check=True)
    await anyio.run_process(
        ["git", "config", "user.name", "Test User"],
        cwd=workspace2,
        check=True,
    )
    await anyio.run_process(
        ["git", "config", "user.email", "test@example.com"],
        cwd=workspace2,
        check=True,
    )
    await anyio.run_process(["git", "add", "."], cwd=workspace2, check=True)
    await anyio.run_process(
        ["git", "commit", "-m", "Initial"],
        cwd=workspace2,
        check=True,
    )

    deps2 = CodingDependencies(workspace_root=workspace2)

    # Initialize git in first workspace
    await anyio.run_process(["git", "init"], cwd=coding_deps.workspace_root, check=True)
    await anyio.run_process(
        ["git", "config", "user.name", "Test User"],
        cwd=coding_deps.workspace_root,
        check=True,
    )
    await anyio.run_process(
        ["git", "config", "user.email", "test@example.com"],
        cwd=coding_deps.workspace_root,
        check=True,
    )
    await anyio.run_process(["git", "add", "."], cwd=coding_deps.workspace_root, check=True)
    await anyio.run_process(
        ["git", "commit", "-m", "Initial"],
        cwd=coding_deps.workspace_root,
        check=True,
    )

    # Call git_status on both workspaces
    result1 = await git.git_status(coding_deps)
    result2 = await git.git_status(deps2)

    # Both should succeed
    assert result1.is_repository is True
    assert result2.is_repository is True

    # Cache should have 2 entries (one for each workspace)
    assert len(git._git_status_cache) == 2


@pytest.mark.anyio
async def test_git_status_cache_returns_consistent_values(
    git_repo: CodingDependencies,
) -> None:
    """Test that cached calls return consistent values using the cache."""
    # Clear cache before test
    git._git_status_cache.clear()

    # First call - cache miss
    result1 = await git.git_status(git_repo)

    # Second call - should use cached result
    result2 = await git.git_status(git_repo)

    # Results should be value-equal, without relying on object identity
    assert result1 == result2
    # Cache should contain a single entry for this workspace
    assert len(git._git_status_cache) == 1


# Tests for git_diff function


@pytest.mark.anyio
async def test_git_diff_no_changes(git_repo: CodingDependencies) -> None:
    """Test git diff with no changes."""
    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "No changes to show" in diff


@pytest.mark.anyio
async def test_git_diff_unstaged_changes(git_repo: CodingDependencies) -> None:
    """Test git diff with unstaged changes."""
    # Modify a file
    original_content = await fs.read_file(git_repo, "README.md")
    new_content = original_content + f"\n\nAdded line: {fake.sentence()}\n"
    await fs.write_file(git_repo, "README.md", new_content, "Test modification")

    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "Unstaged Changes" in diff
    assert "README.md" in diff
    assert "Added line" in diff
    assert "+++" in diff  # Unified diff format markers
    assert "---" in diff


@pytest.mark.anyio
async def test_git_diff_staged_changes(git_repo: CodingDependencies) -> None:
    """Test git diff with staged changes."""
    import anyio

    # Modify and stage a file
    original_content = await fs.read_file(git_repo, "README.md")
    new_content = original_content + f"\n\nStaged line: {fake.sentence()}\n"
    await fs.write_file(git_repo, "README.md", new_content, "Test modification")

    # Stage the change
    await anyio.run_process(
        ["git", "add", "README.md"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "Staged Changes" in diff
    assert "README.md" in diff
    assert "Staged line" in diff


@pytest.mark.anyio
async def test_git_diff_mixed_changes(git_repo: CodingDependencies) -> None:
    """Test git diff with both staged and unstaged changes."""
    import anyio

    # Modify and stage a file
    original = await fs.read_file(git_repo, "README.md")
    staged_content = original + f"\n\nStaged: {fake.sentence()}\n"
    await fs.write_file(git_repo, "README.md", staged_content, "Staged mod")
    await anyio.run_process(
        ["git", "add", "README.md"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    # Add more unstaged changes
    unstaged_content = staged_content + f"\nUnstaged: {fake.sentence()}\n"
    await fs.write_file(git_repo, "README.md", unstaged_content, "Unstaged mod")

    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "Staged Changes" in diff
    assert "Unstaged Changes" in diff
    assert "README.md" in diff


@pytest.mark.anyio
async def test_git_diff_specific_file(git_repo: CodingDependencies) -> None:
    """Test git diff for specific file."""
    # Modify multiple files
    await fs.write_file(git_repo, "README.md", fake.text(), "Modify README")
    await fs.write_file(git_repo, "src/main.py", fake.text(), "Modify main")

    # Get diff for specific file
    diff = await git.git_diff(git_repo, file_path="README.md")

    assert isinstance(diff, str)
    assert "README.md" in diff
    # src/main.py should not be in this diff
    assert "src/main.py" not in diff or "No changes" in diff


@pytest.mark.anyio
async def test_git_diff_between_commits(git_repo: CodingDependencies) -> None:
    """Test git diff between commits."""
    import anyio

    # Create a second commit
    modification = f"\n\nSecond commit: {fake.sentence()}\n"
    original = await fs.read_file(git_repo, "README.md")
    await fs.write_file(git_repo, "README.md", original + modification, "Modify")
    await anyio.run_process(
        ["git", "add", "README.md"],
        cwd=git_repo.workspace_root,
        check=True,
    )
    await anyio.run_process(
        ["git", "commit", "-m", "Second commit"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    # Diff between HEAD and HEAD~1
    diff = await git.git_diff(git_repo, ref1="HEAD~1", ref2="HEAD")

    assert isinstance(diff, str)
    assert "README.md" in diff
    assert "Second commit" in diff
    # Should not have staged/unstaged headers when comparing refs
    assert "Staged Changes" not in diff
    assert "Unstaged Changes" not in diff


@pytest.mark.anyio
async def test_git_diff_with_ref(git_repo: CodingDependencies) -> None:
    """Test git diff from specific ref to working tree."""
    # Modify file without committing
    original = await fs.read_file(git_repo, "README.md")
    new_content = original + f"\n\nUncommitted: {fake.sentence()}\n"
    await fs.write_file(git_repo, "README.md", new_content, "Test modification")

    # Diff from HEAD to working tree
    diff = await git.git_diff(git_repo, ref1="HEAD")

    assert isinstance(diff, str)
    assert "README.md" in diff
    assert "Uncommitted" in diff


@pytest.mark.anyio
async def test_git_diff_non_git_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test git diff on non-git directory."""
    diff = await git.git_diff(coding_deps)

    assert isinstance(diff, str)
    assert "Error" in diff
    # Git error messages may vary, check for either common error message
    assert "not a git repository" in diff.lower() or "unknown option" in diff.lower()


@pytest.mark.anyio
async def test_git_diff_in_subdirectory(git_repo: CodingDependencies) -> None:
    """Test git diff from subdirectory."""
    # Modify file in subdirectory
    await fs.write_file(git_repo, "src/main.py", fake.text(), "Modify in subdir")

    # Get diff from subdirectory
    diff = await git.git_diff(git_repo, cwd="src")

    assert isinstance(diff, str)
    assert "src/main.py" in diff


@pytest.mark.anyio
async def test_git_diff_invalid_directory(
    git_repo: CodingDependencies,
) -> None:
    """Test git diff with invalid working directory."""
    diff = await git.git_diff(git_repo, cwd=fake.uuid4())

    assert isinstance(diff, str)
    assert "Error" in diff
    assert "not a directory" in diff


@pytest.mark.anyio
async def test_git_diff_directory_is_file(
    git_repo: CodingDependencies,
) -> None:
    """Test git diff when cwd is a file."""
    diff = await git.git_diff(git_repo, cwd="README.md")

    assert isinstance(diff, str)
    assert "Error" in diff
    assert "not a directory" in diff


@pytest.mark.anyio
async def test_git_diff_outside_workspace(
    git_repo: CodingDependencies,
) -> None:
    """Test that git diff outside workspace is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        await git.git_diff(git_repo, cwd="..")


@pytest.mark.anyio
async def test_git_diff_nonexistent_file(git_repo: CodingDependencies) -> None:
    """Test git diff for nonexistent file."""
    diff = await git.git_diff(git_repo, file_path=fake.file_name())

    assert isinstance(diff, str)
    # Git doesn't error for nonexistent files, just shows no changes
    assert "No changes" in diff or diff == ""


@pytest.mark.anyio
async def test_git_diff_invalid_ref(git_repo: CodingDependencies) -> None:
    """Test git diff with invalid ref."""
    diff = await git.git_diff(git_repo, ref1=fake.uuid4())

    assert isinstance(diff, str)
    assert "Error" in diff


@pytest.mark.anyio
async def test_git_diff_unified_format(git_repo: CodingDependencies) -> None:
    """Test that git diff returns unified diff format."""
    # Create a known change
    await fs.write_file(
        git_repo,
        "test_diff.txt",
        "line 1\nline 2\nline 3\n",
        "Create test file",
    )

    import anyio

    await anyio.run_process(
        ["git", "add", "test_diff.txt"],
        cwd=git_repo.workspace_root,
        check=True,
    )
    await anyio.run_process(
        ["git", "commit", "-m", "Add test file"],
        cwd=git_repo.workspace_root,
        check=True,
    )

    # Modify the file
    await fs.write_file(
        git_repo,
        "test_diff.txt",
        "line 1\nmodified line 2\nline 3\n",
        "Modify test file",
    )

    diff = await git.git_diff(git_repo, file_path="test_diff.txt")

    assert isinstance(diff, str)
    # Check for unified diff format markers
    assert "@@" in diff  # Hunk header
    assert "-line 2" in diff  # Removed line
    assert "+modified line 2" in diff  # Added line


@pytest.mark.anyio
async def test_git_diff_new_file(git_repo: CodingDependencies) -> None:
    """Test git diff for newly added file."""
    import anyio

    # Create and stage a new file
    new_file = f"new_file_{fake.uuid4()}.txt"
    content = fake.text()
    await fs.write_file(git_repo, new_file, content, "Create new file")
    await anyio.run_process(
        ["git", "add", new_file],
        cwd=git_repo.workspace_root,
        check=True,
    )

    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "Staged Changes" in diff
    assert new_file in diff
    # New file should show all lines as additions
    assert "+++" in diff


@pytest.mark.anyio
async def test_git_diff_deleted_file(git_repo: CodingDependencies) -> None:
    """Test git diff for deleted file."""

    # Delete a tracked file
    file_to_delete = git_repo.workspace_root / "src" / "__init__.py"
    file_to_delete.unlink()

    diff = await git.git_diff(git_repo)

    assert isinstance(diff, str)
    assert "src/__init__.py" in diff or "Unstaged Changes" in diff
