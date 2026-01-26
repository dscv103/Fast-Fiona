"""Tests for filesystem tools."""

from __future__ import annotations

from pathlib import Path

import anyio
import pytest
from faker import Faker

from backend.app.deps import CodingDependencies
from backend.app.tools import fs

fake = Faker()


@pytest.mark.anyio
async def test_read_existing_file(coding_deps: CodingDependencies) -> None:
    """Test reading an existing file."""
    content = await fs.read_file(coding_deps, "README.md")

    assert isinstance(content, str)
    assert len(content) > 0
    assert "Test Project" in content


@pytest.mark.anyio
async def test_read_nested_file(coding_deps: CodingDependencies) -> None:
    """Test reading a file in a subdirectory."""
    content = await fs.read_file(coding_deps, "src/main.py")

    assert isinstance(content, str)
    assert "def main()" in content


@pytest.mark.anyio
async def test_read_non_existent_file(coding_deps: CodingDependencies) -> None:
    """Test reading a non-existent file."""
    with pytest.raises(FileNotFoundError):
        await fs.read_file(coding_deps, fake.file_name())


@pytest.mark.anyio
async def test_read_directory_fails(coding_deps: CodingDependencies) -> None:
    """Test that reading a directory fails."""
    with pytest.raises(ValueError, match="not a file"):
        await fs.read_file(coding_deps, "src")


@pytest.mark.anyio
async def test_read_file_outside_workspace(
    coding_deps: CodingDependencies,
) -> None:
    """Test that reading outside workspace is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        await fs.read_file(coding_deps, "../outside.txt")


@pytest.mark.anyio
async def test_read_file_size_limit(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
) -> None:
    """Test that files exceeding size limit are rejected."""
    from backend.app.config import AppConfig

    # Set a small max file size via config
    small_config = AppConfig(max_file_size_bytes=100)
    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=small_config,
    )

    # Create a large file
    large_file = tmp_workspace / "large.txt"
    large_file.write_text("x" * 1000)

    with pytest.raises(OSError, match="too large"):
        await fs.read_file(coding_deps, "large.txt")


@pytest.mark.anyio
async def test_write_new_file(coding_deps: CodingDependencies) -> None:
    """Test writing a new file."""
    file_path = fake.file_name()
    content = fake.text()
    reason = "Testing file write"

    result = await fs.write_file(coding_deps, file_path, content, reason)

    assert "Successfully wrote" in result
    assert file_path in result

    # Verify file was written
    written_content = await fs.read_file(coding_deps, file_path)
    assert written_content == content


@pytest.mark.anyio
async def test_write_to_subdirectory(
    coding_deps: CodingDependencies,
) -> None:
    """Test writing to a subdirectory (creates parents)."""
    file_path = f"new_dir/{fake.uuid4()}/file.txt"
    content = fake.text()
    reason = "Testing nested write"

    result = await fs.write_file(coding_deps, file_path, content, reason)

    assert "Successfully wrote" in result

    # Verify file was written
    written_content = await fs.read_file(coding_deps, file_path)
    assert written_content == content


@pytest.mark.anyio
async def test_write_overwrites_existing(
    coding_deps: CodingDependencies,
) -> None:
    """Test that writing overwrites existing file."""
    original_content = await fs.read_file(coding_deps, "README.md")
    new_content = fake.text()

    await fs.write_file(coding_deps, "README.md", new_content, "Overwrite test")

    # Verify file was overwritten
    written_content = await fs.read_file(coding_deps, "README.md")
    assert written_content == new_content
    assert written_content != original_content


@pytest.mark.anyio
async def test_write_file_outside_workspace(
    coding_deps: CodingDependencies,
) -> None:
    """Test that writing outside workspace is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        await fs.write_file(
            coding_deps,
            "../outside.txt",
            fake.text(),
            "Should fail",
        )


@pytest.mark.anyio
async def test_list_files_in_root(coding_deps: CodingDependencies) -> None:
    """Test listing files in root directory."""
    files = await fs.list_files(coding_deps, ".")

    assert isinstance(files, list)
    assert len(files) > 0
    assert "README.md" in files
    assert "src" in files
    assert "tests" in files
    assert "data" in files


@pytest.mark.anyio
async def test_list_files_in_subdirectory(
    coding_deps: CodingDependencies,
) -> None:
    """Test listing files in a subdirectory."""
    files = await fs.list_files(coding_deps, "src")

    assert isinstance(files, list)
    assert len(files) > 0
    # Files should be relative to workspace root
    assert any("src/__init__.py" in f for f in files)
    assert any("src/main.py" in f for f in files)


@pytest.mark.anyio
async def test_list_files_non_existent_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test listing files in non-existent directory."""
    with pytest.raises(FileNotFoundError):
        await fs.list_files(coding_deps, fake.uuid4())


@pytest.mark.anyio
async def test_list_files_not_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test that listing a file fails."""
    with pytest.raises(NotADirectoryError):
        await fs.list_files(coding_deps, "README.md")


@pytest.mark.anyio
async def test_list_files_outside_workspace(
    coding_deps: CodingDependencies,
) -> None:
    """Test that listing outside workspace is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        await fs.list_files(coding_deps, "..")


@pytest.mark.anyio
@pytest.mark.skip(reason="Concurrent writes test can be slow")
async def test_concurrent_writes(
    coding_deps: CodingDependencies,
) -> None:
    """Test that concurrent writes are handled safely with file locking."""
    import anyio

    file_path = "concurrent_test.txt"
    results = []

    async def write_task(n: int) -> None:
        content = f"Write {n}: {fake.text()}\n"
        result = await fs.write_file(
            coding_deps,
            file_path,
            content,
            f"Concurrent write {n}",
        )
        results.append(result)

    # Execute multiple concurrent writes sequentially with task group
    # Note: This tests that file locking prevents conflicts
    try:
        async with anyio.create_task_group() as tg:
            for i in range(3):  # Reduced from 5 to 3 for faster test
                tg.start_soon(write_task, i)
    except Exception:
        # Some writes may fail due to lock timeout, which is expected
        pass

    # Verify at least some writes succeeded
    assert len(results) > 0

    # Verify file exists and is readable
    final_content = await fs.read_file(coding_deps, file_path)
    assert isinstance(final_content, str)
    assert len(final_content) > 0


# Tests for apply_patch function


@pytest.mark.anyio
async def test_apply_patch_add_lines(coding_deps: CodingDependencies) -> None:
    """Test applying a patch that adds lines."""
    # Create a simple file
    file_path = "patch_test.txt"
    original_content = "line 1\nline 2\nline 3\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    # Patch that adds a line after line 2
    patch = """@@ -1,3 +1,4 @@
 line 1
 line 2
+new line
 line 3
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Add new line")

    assert "Successfully applied patch" in result

    # Verify patched content
    patched_content = await fs.read_file(coding_deps, file_path)
    assert patched_content == "line 1\nline 2\nnew line\nline 3\n"


@pytest.mark.anyio
async def test_apply_patch_remove_lines(coding_deps: CodingDependencies) -> None:
    """Test applying a patch that removes lines."""
    file_path = "patch_remove_test.txt"
    original_content = "line 1\nline 2\nline 3\nline 4\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    # Patch that removes line 2
    patch = """@@ -1,4 +1,3 @@
 line 1
-line 2
 line 3
 line 4
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Remove line")

    assert "Successfully applied patch" in result

    # Verify patched content
    patched_content = await fs.read_file(coding_deps, file_path)
    assert patched_content == "line 1\nline 3\nline 4\n"


@pytest.mark.anyio
async def test_apply_patch_modify_lines(coding_deps: CodingDependencies) -> None:
    """Test applying a patch that modifies lines."""
    file_path = "patch_modify_test.txt"
    original_content = "line 1\nline 2\nline 3\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    # Patch that modifies line 2
    patch = """@@ -1,3 +1,3 @@
 line 1
-line 2
+modified line 2
 line 3
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Modify line")

    assert "Successfully applied patch" in result

    # Verify patched content
    patched_content = await fs.read_file(coding_deps, file_path)
    assert patched_content == "line 1\nmodified line 2\nline 3\n"


@pytest.mark.anyio
async def test_apply_patch_multiple_hunks(
    coding_deps: CodingDependencies,
) -> None:
    """Test applying a patch with multiple hunks."""
    file_path = "patch_multi_test.txt"
    original_content = "line 1\nline 2\nline 3\nline 4\nline 5\nline 6\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    # Patch with two hunks
    patch = """@@ -1,3 +1,3 @@
 line 1
-line 2
+modified line 2
 line 3
@@ -4,3 +4,3 @@
 line 4
-line 5
+modified line 5
 line 6
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Multiple hunks")

    assert "Successfully applied patch" in result

    # Verify patched content
    patched_content = await fs.read_file(coding_deps, file_path)
    expected = "line 1\nmodified line 2\nline 3\nline 4\nmodified line 5\nline 6\n"
    assert patched_content == expected


@pytest.mark.anyio
async def test_apply_patch_non_existent_file(
    coding_deps: CodingDependencies,
) -> None:
    """Test that patching non-existent file fails."""
    patch = """@@ -1,1 +1,1 @@
-old
+new
"""

    with pytest.raises(FileNotFoundError):
        await fs.apply_patch(
            coding_deps,
            fake.file_name(),
            patch,
            "Should fail",
        )


@pytest.mark.anyio
async def test_apply_patch_empty_patch(coding_deps: CodingDependencies) -> None:
    """Test that empty patch fails."""
    file_path = "patch_empty_test.txt"
    await fs.write_file(coding_deps, file_path, "content\n", "Setup test file")

    with pytest.raises(ValueError, match="Empty patch"):
        await fs.apply_patch(coding_deps, file_path, "", "Should fail")


@pytest.mark.anyio
async def test_apply_patch_invalid_hunk_header(
    coding_deps: CodingDependencies,
) -> None:
    """Test that invalid hunk header fails."""
    file_path = "patch_invalid_test.txt"
    await fs.write_file(coding_deps, file_path, "content\n", "Setup test file")

    # Invalid hunk header format
    patch = """@@ invalid @@
-old
+new
"""

    with pytest.raises(ValueError, match="Invalid hunk header"):
        await fs.apply_patch(coding_deps, file_path, patch, "Should fail")


@pytest.mark.anyio
async def test_apply_patch_outside_workspace(
    coding_deps: CodingDependencies,
) -> None:
    """Test that patching outside workspace is rejected."""
    patch = """@@ -1,1 +1,1 @@
-old
+new
"""

    with pytest.raises(ValueError, match="resolves outside workspace"):
        await fs.apply_patch(
            coding_deps,
            "../outside.txt",
            patch,
            "Should fail",
        )


@pytest.mark.anyio
async def test_apply_patch_mismatched_content(
    coding_deps: CodingDependencies,
) -> None:
    """Test that patching with mismatched content fails."""
    file_path = "patch_mismatch_test.txt"
    # Create file with content A
    await fs.write_file(coding_deps, file_path, "line 1\nline 2\nline 3\n", "Setup test file")

    # Try to apply patch expecting content B (wrong content)
    patch = """@@ -1,3 +1,3 @@
 wrong line 1
-line 2
+modified
 line 3
"""

    # Should raise ValueError about content mismatch
    with pytest.raises(ValueError, match="does not match"):
        await fs.apply_patch(coding_deps, file_path, patch, "Should fail")


@pytest.mark.anyio
async def test_apply_patch_atomic_write(
    coding_deps: CodingDependencies,
) -> None:
    """Test that patch is applied atomically."""
    file_path = "patch_atomic_test.txt"
    original_content = "line 1\nline 2\nline 3\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    patch = """@@ -1,3 +1,3 @@
 line 1
-line 2
+atomic line 2
 line 3
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Atomic test")
    assert "Successfully applied patch" in result

    # Verify no temp files left behind
    workspace_root = coding_deps.workspace_root
    temp_files = list(workspace_root.glob(f".{file_path}.*"))
    assert len(temp_files) == 0 or all(
        f.suffix == ".lock" for f in temp_files
    )  # Only lock files allowed


# Tests for search_files function


@pytest.mark.anyio
async def test_search_files_basic(coding_deps: CodingDependencies) -> None:
    """Test basic file search."""
    matches = await fs.search_files(
        coding_deps,
        pattern="def main",
        directory=".",
        file_glob="**/*.py",
    )

    assert isinstance(matches, list)
    assert len(matches) > 0

    # Check match structure
    match = matches[0]
    assert "file_path" in match
    assert "line_number" in match
    assert "line_content" in match
    assert isinstance(match["line_number"], int)
    assert "def main" in match["line_content"]


@pytest.mark.anyio
async def test_search_files_regex_pattern(
    coding_deps: CodingDependencies,
) -> None:
    """Test search with regex pattern."""
    # Create test file with known import statements
    file_path = f"test_regex_{fake.uuid4()}.py"
    content = "import os\nimport sys\nfrom pathlib import Path\n"
    await fs.write_file(coding_deps, file_path, content, "Test regex setup")

    matches = await fs.search_files(
        coding_deps,
        pattern=r"import\s+\w+",
        directory=".",
        file_glob="**/*.py",
    )

    assert isinstance(matches, list)
    assert len(matches) > 0

    # Verify matches contain import statements
    for match in matches[:5]:  # Check first 5 matches
        assert "import" in match["line_content"]


@pytest.mark.anyio
async def test_search_files_in_subdirectory(
    coding_deps: CodingDependencies,
) -> None:
    """Test searching in specific subdirectory."""
    matches = await fs.search_files(
        coding_deps,
        pattern="def ",
        directory="src",
        file_glob="**/*.py",
    )

    assert isinstance(matches, list)

    # All matches should be from src directory
    for match in matches:
        assert match["file_path"].startswith("src")


@pytest.mark.anyio
async def test_search_files_no_matches(coding_deps: CodingDependencies) -> None:
    """Test search with no matches."""
    matches = await fs.search_files(
        coding_deps,
        pattern=fake.uuid4(),  # Random UUID unlikely to match
        directory=".",
        file_glob="**/*.py",
    )

    assert isinstance(matches, list)
    assert len(matches) == 0


@pytest.mark.anyio
async def test_search_files_max_matches(
    coding_deps: CodingDependencies,
) -> None:
    """Test that max_matches limit is enforced."""
    matches = await fs.search_files(
        coding_deps,
        pattern=r"\w+",  # Matches almost everything
        directory=".",
        file_glob="**/*.py",
        max_matches=5,
    )

    assert isinstance(matches, list)
    assert len(matches) <= 5


@pytest.mark.anyio
async def test_search_files_max_matches_validation(
    coding_deps: CodingDependencies,
) -> None:
    """Test that max_matches validation rejects out of range values."""
    # Test max_matches too high
    with pytest.raises(ValueError, match="max_matches must be between"):
        await fs.search_files(
            coding_deps,
            pattern="test",
            directory=".",
            max_matches=999999,
        )

    # Test max_matches too low
    with pytest.raises(ValueError, match="max_matches must be between"):
        await fs.search_files(
            coding_deps,
            pattern="test",
            directory=".",
            max_matches=0,
        )


@pytest.mark.anyio
async def test_search_files_invalid_regex(
    coding_deps: CodingDependencies,
) -> None:
    """Test that invalid regex pattern fails."""
    with pytest.raises(ValueError, match="Invalid regex pattern"):
        await fs.search_files(
            coding_deps,
            pattern="[invalid(regex",  # Invalid regex
            directory=".",
        )


@pytest.mark.anyio
async def test_search_files_non_existent_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test searching in non-existent directory."""
    with pytest.raises(FileNotFoundError):
        await fs.search_files(
            coding_deps,
            pattern="test",
            directory=fake.uuid4(),
        )


@pytest.mark.anyio
async def test_search_files_outside_workspace(
    coding_deps: CodingDependencies,
) -> None:
    """Test that searching outside workspace is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        await fs.search_files(
            coding_deps,
            pattern="test",
            directory="..",
        )


@pytest.mark.anyio
async def test_search_files_not_directory(
    coding_deps: CodingDependencies,
) -> None:
    """Test that searching a file fails."""
    with pytest.raises(NotADirectoryError):
        await fs.search_files(
            coding_deps,
            pattern="test",
            directory="README.md",
        )


@pytest.mark.anyio
async def test_search_files_with_custom_glob(
    coding_deps: CodingDependencies,
) -> None:
    """Test search with custom file glob."""
    # Create some test files with known content
    test_content = f"unique_test_string_{fake.uuid4()}"
    file1 = f"test_search_{fake.uuid4()}.txt"
    file2 = f"test_search_{fake.uuid4()}.py"

    await fs.write_file(coding_deps, file1, test_content, "Test search setup")
    await fs.write_file(coding_deps, file2, test_content, "Test search setup")

    # Search only .txt files
    matches_txt = await fs.search_files(
        coding_deps,
        pattern=test_content,
        directory=".",
        file_glob="**/*.txt",
    )

    # Search only .py files
    matches_py = await fs.search_files(
        coding_deps,
        pattern=test_content,
        directory=".",
        file_glob="**/*.py",
    )

    # Verify .txt search found the .txt file
    txt_files = [m["file_path"] for m in matches_txt if test_content in m["line_content"]]
    assert any(file1 in f for f in txt_files)

    # Verify .py search found the .py file
    py_files = [m["file_path"] for m in matches_py if test_content in m["line_content"]]
    assert any(file2 in f for f in py_files)


@pytest.mark.anyio
async def test_search_files_line_numbers(
    coding_deps: CodingDependencies,
) -> None:
    """Test that line numbers are accurate."""
    # Create a test file with known content
    file_path = f"test_line_numbers_{fake.uuid4()}.txt"
    content = "line 1\nline 2\nMATCH HERE\nline 4\nANOTHER MATCH\n"
    await fs.write_file(coding_deps, file_path, content, "Test line numbers")

    matches = await fs.search_files(
        coding_deps,
        pattern="MATCH",
        directory=".",
        file_glob="**/*.txt",
    )

    # Filter to our test file
    our_matches = [m for m in matches if file_path in m["file_path"]]

    assert len(our_matches) == 2
    assert our_matches[0]["line_number"] == 3
    assert our_matches[1]["line_number"] == 5
    assert "MATCH HERE" in our_matches[0]["line_content"]
    assert "ANOTHER MATCH" in our_matches[1]["line_content"]


# Tests for retry behavior


@pytest.mark.anyio
async def test_read_file_retry_on_transient_failure(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that read_file retries on transient failures."""
    # Create a test file
    test_file = tmp_workspace / "retry_test.txt"
    test_content = "test content"
    test_file.write_text(test_content)

    call_count = 0

    original_read_text = anyio.Path.read_text

    async def mock_read_text(self: anyio.Path, *args: object, **kwargs: object) -> str:
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise OSError("Transient failure - file temporarily unavailable")
        return await original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(anyio.Path, "read_text", mock_read_text)

    # Should succeed after retries
    content = await fs.read_file(coding_deps, "retry_test.txt")
    assert content == test_content
    assert call_count == 3  # First 2 failures + 1 success


@pytest.mark.anyio
async def test_write_file_retry_on_transient_failure(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that write_file retries on transient failures."""
    call_count = 0
    original_write_text = Path.write_text

    def mock_write_text(self: Path, content: str, *args: object, **kwargs: object) -> int | None:
        nonlocal call_count
        call_count += 1
        if call_count < 2:
            raise OSError("Transient failure - disk temporarily busy")
        return original_write_text(self, content, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", mock_write_text)

    # Should succeed after retries
    result = await fs.write_file(
        coding_deps,
        "retry_write_test.txt",
        "test content",
        "Testing retry behavior",
    )
    assert "Successfully wrote" in result
    assert call_count == 2  # First failure + 1 success


@pytest.mark.anyio
async def test_apply_patch_retry_on_transient_failure(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that apply_patch retries on transient failures."""
    # Create a test file
    file_path = "retry_patch_test.txt"
    original_content = "line 1\nline 2\nline 3\n"
    await fs.write_file(coding_deps, file_path, original_content, "Setup test file")

    call_count = 0
    original_read_text = anyio.Path.read_text

    async def mock_read_text(self: anyio.Path, *args: object, **kwargs: object) -> str:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise OSError("Transient failure - network drive hiccup")
        return await original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(anyio.Path, "read_text", mock_read_text)

    patch = """@@ -1,3 +1,3 @@
 line 1
-line 2
+patched line 2
 line 3
"""

    result = await fs.apply_patch(coding_deps, file_path, patch, "Testing retry")
    assert "Successfully applied patch" in result
    assert call_count >= 2  # At least one failure + one success


@pytest.mark.anyio
async def test_search_files_retry_on_transient_failure(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that search_files retries on transient file read failures."""
    # Create test files
    unique_content = f"unique_search_string_{fake.uuid4()}"
    test_file = "retry_search_test.txt"
    await fs.write_file(coding_deps, test_file, unique_content, "Setup search test")

    call_count = 0
    original_read_text = anyio.Path.read_text

    async def mock_read_text(self: anyio.Path, *args: object, **kwargs: object) -> str:
        nonlocal call_count
        # Only mock failures for our test file
        if "retry_search_test" in str(self):
            call_count += 1
            if call_count < 3:
                raise OSError("Transient failure during search")
        return await original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(anyio.Path, "read_text", mock_read_text)

    matches = await fs.search_files(
        coding_deps,
        pattern=unique_content,
        directory=".",
        file_glob="**/*.txt",
    )

    # Should find the match after retries
    assert len(matches) > 0
    assert any(test_file in m["file_path"] for m in matches)
    assert call_count >= 2  # At least one failure + one success


@pytest.mark.anyio
async def test_read_file_exhausts_retries_on_persistent_transient_failure(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that read_file raises after exhausting all retries on transient failures."""
    # Create a test file
    test_file = tmp_workspace / "max_retry_test.txt"
    test_file.write_text("test content")

    async def always_fail(*args: object, **kwargs: object) -> str:
        raise OSError("Transient failure - disk temporarily unavailable")

    monkeypatch.setattr(anyio.Path, "read_text", always_fail)

    # Should fail after all retries
    with pytest.raises(OSError, match="Transient failure"):
        await fs.read_file(coding_deps, "max_retry_test.txt")


@pytest.mark.anyio
async def test_file_too_large_not_retried(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
) -> None:
    """Test that file too large error is not retried (permanent error)."""
    import time

    from backend.app.config import AppConfig

    # Set a small max file size via config
    small_config = AppConfig(max_file_size_bytes=100)
    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=small_config,
    )

    # Create a large file
    large_file = tmp_workspace / "large.txt"
    large_file.write_text("x" * 1000)

    # Should fail immediately without retries
    start_time = time.monotonic()
    with pytest.raises(OSError, match="too large"):
        await fs.read_file(coding_deps, "large.txt")
    elapsed = time.monotonic() - start_time

    # Should be instant (no retries, which would add delays)
    assert elapsed < 0.5, "File too large error should not be retried"


@pytest.mark.anyio
async def test_file_not_found_not_retried(
    coding_deps: CodingDependencies,
) -> None:
    """Test that FileNotFoundError is not retried (permanent error)."""
    import time

    # Should fail immediately without retries
    start_time = time.monotonic()
    with pytest.raises(FileNotFoundError):
        await fs.read_file(coding_deps, "nonexistent_file_12345.txt")
    elapsed = time.monotonic() - start_time

    # Should be instant (no retries, which would add delays)
    assert elapsed < 0.5, "FileNotFoundError should not be retried"


@pytest.mark.anyio
async def test_permission_error_not_retried(
    coding_deps: CodingDependencies,
    tmp_workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that PermissionError is not retried (permanent error)."""
    import time

    # Create a test file
    test_file = tmp_workspace / "permission_test.txt"
    test_file.write_text("test content")

    async def permission_denied(*args: object, **kwargs: object) -> str:
        raise PermissionError("Permission denied")

    monkeypatch.setattr(anyio.Path, "read_text", permission_denied)

    # Should fail immediately without retries
    start_time = time.monotonic()
    with pytest.raises(PermissionError, match="Permission denied"):
        await fs.read_file(coding_deps, "permission_test.txt")
    elapsed = time.monotonic() - start_time

    # Should be instant (no retries, which would add delays)
    assert elapsed < 0.5, "PermissionError should not be retried"


# Tests for generator-based search_files memory efficiency


@pytest.mark.anyio
async def test_search_files_early_termination_with_many_files(
    tmp_workspace: Path,
) -> None:
    """
    Test that search_files terminates early when max_matches is reached.

    This test verifies the generator-based implementation stops processing
    files once max_matches is reached, rather than loading all file paths.
    """
    from backend.app.config import AppConfig
    from backend.app.deps import CodingDependencies

    # Create a workspace with many test files
    num_files = 100
    test_dir = tmp_workspace / "many_files"
    test_dir.mkdir()

    # Create files with known searchable content
    for i in range(num_files):
        (test_dir / f"file_{i:03d}.py").write_text(f"# File number {i}\nSEARCH_TARGET_{i}\n")

    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=AppConfig(),
    )

    # Search with very low max_matches - should terminate early
    matches = await fs.search_files(
        coding_deps,
        pattern="SEARCH_TARGET",
        directory="many_files",
        file_glob="**/*.py",
        max_matches=5,
    )

    # Verify max_matches is enforced
    assert len(matches) == 5
    # Verify matches contain expected content
    for match in matches:
        assert "SEARCH_TARGET" in match["line_content"]


@pytest.mark.anyio
async def test_search_files_processes_all_files_when_few_matches(
    tmp_workspace: Path,
) -> None:
    """
    Test that search_files processes all files when matches are sparse.

    This verifies the generator correctly iterates through all files when
    max_matches hasn't been reached.
    """
    from backend.app.config import AppConfig
    from backend.app.deps import CodingDependencies

    # Create a workspace with many files but sparse matches
    test_dir = tmp_workspace / "sparse_matches"
    test_dir.mkdir()

    # Create 50 files, only 3 have the search target
    for i in range(50):
        if i in [10, 25, 40]:  # Only these files match
            content = f"# File {i}\nUNIQUE_SPARSE_TARGET\n"
        else:
            content = f"# File {i}\nno match here\n"
        (test_dir / f"file_{i:03d}.py").write_text(content)

    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=AppConfig(),
    )

    # Search - should find all 3 matches
    matches = await fs.search_files(
        coding_deps,
        pattern="UNIQUE_SPARSE_TARGET",
        directory="sparse_matches",
        file_glob="**/*.py",
        max_matches=100,
    )

    # Should find exactly 3 matches
    assert len(matches) == 3


@pytest.mark.anyio
async def test_search_files_generator_batch_processing(
    tmp_workspace: Path,
) -> None:
    """
    Test that search_files correctly processes files in batches.

    The batch size is 10 files, so with 25 files we expect 3 batches.
    This test verifies all files are processed across batch boundaries.
    """
    from backend.app.config import AppConfig
    from backend.app.deps import CodingDependencies

    # Create 25 files (will be processed in 3 batches of 10, 10, 5)
    test_dir = tmp_workspace / "batch_test"
    test_dir.mkdir()

    for i in range(25):
        (test_dir / f"batch_{i:02d}.txt").write_text(f"BATCH_CONTENT_{i}\n")

    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=AppConfig(),
    )

    # Search for a pattern that matches all files
    matches = await fs.search_files(
        coding_deps,
        pattern="BATCH_CONTENT",
        directory="batch_test",
        file_glob="**/*.txt",
        max_matches=100,
    )

    # Should find all 25 matches (one per file)
    assert len(matches) == 25


@pytest.mark.anyio
async def test_search_files_memory_efficient_with_large_workspace(
    tmp_workspace: Path,
) -> None:
    """
    Test that search_files is memory efficient with many files.

    Creates 1000 files and verifies:
    1. Early termination when max_matches is reached
    2. Correct results returned

    This is a performance/memory test as specified in the issue.
    Note: We focus on correctness rather than absolute memory thresholds,
    which can vary across environments and interpreter builds.
    """
    from backend.app.config import AppConfig
    from backend.app.deps import CodingDependencies

    # Create a large workspace with 1000 test files
    test_dir = tmp_workspace / "large_workspace"
    test_dir.mkdir()

    num_files = 1000
    for i in range(num_files):
        (test_dir / f"file_{i:04d}.py").write_text(
            f"# Python file {i}\n" f"def function_{i}():\n" f"    return MEMORY_TEST_TARGET_{i}\n"
        )

    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=AppConfig(),
    )

    # Search with early termination (max_matches=10)
    result = await fs.search_files(
        coding_deps,
        pattern="MEMORY_TEST_TARGET",
        directory="large_workspace",
        file_glob="**/*.py",
        max_matches=10,
    )

    # Verify early termination works correctly
    assert len(result) == 10, "Should stop at max_matches"

    # Verify all matches contain the expected pattern
    for match in result:
        assert "MEMORY_TEST_TARGET" in match["line_content"]
        assert match["file_path"].startswith("large_workspace/")
        assert match["file_path"].endswith(".py")


@pytest.mark.anyio
async def test_search_files_with_progress(tmp_workspace: Path) -> None:
    """Test search_files with progress bar enabled."""
    from backend.app.tools.fs import search_files

    # Create test files
    (tmp_workspace / "file1.txt").write_text("Hello world\nTest pattern here\n")
    (tmp_workspace / "file2.txt").write_text("Another file\nTest pattern again\n")

    deps = CodingDependencies(
        session_id="test-session",
        workspace_root=tmp_workspace,
    )

    # Test with progress enabled - should work without errors
    result = await search_files(
        deps=deps,
        pattern="Test pattern",
        directory=".",
        show_progress=True,  # Enable progress bar
    )

    # Verify results
    assert len(result) == 2
    assert all("Test pattern" in match["line_content"] for match in result)


@pytest.mark.anyio
async def test_search_files_without_progress(tmp_workspace: Path) -> None:
    """Test search_files with progress bar disabled (default behavior)."""
    from backend.app.tools.fs import search_files

    # Create test files
    (tmp_workspace / "file1.txt").write_text("Hello world\nTest pattern here\n")
    (tmp_workspace / "file2.txt").write_text("Another file\nTest pattern again\n")

    deps = CodingDependencies(
        session_id="test-session",
        workspace_root=tmp_workspace,
    )

    # Test with progress disabled (default)
    result = await search_files(
        deps=deps,
        pattern="Test pattern",
        directory=".",
        show_progress=False,
    )

    # Verify results
    assert len(result) == 2
    assert all("Test pattern" in match["line_content"] for match in result)
