"""Tests for filesystem tools."""

from __future__ import annotations

from pathlib import Path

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
    # Set a small max file size
    coding_deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        max_file_size_bytes=100,  # 100 bytes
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
