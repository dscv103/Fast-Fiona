"""Tests for AppConfig."""

from __future__ import annotations

from faker import Faker

from backend.app.config import (
    DEFAULT_GIT_CACHE_MAXSIZE,
    DEFAULT_GIT_CACHE_TTL_SEC,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    DEFAULT_MAX_SEARCH_MATCHES,
    DEFAULT_SHELL_TIMEOUT_SEC,
    AppConfig,
)

fake = Faker()


def test_module_level_constants() -> None:
    """Test that module-level constants are defined correctly."""
    assert DEFAULT_MAX_FILE_SIZE_BYTES == 10 * 1024 * 1024  # 10 MB
    assert DEFAULT_MAX_SEARCH_MATCHES == 100
    assert DEFAULT_SHELL_TIMEOUT_SEC == 900  # 15 minutes
    assert DEFAULT_GIT_CACHE_TTL_SEC == 5
    assert DEFAULT_GIT_CACHE_MAXSIZE == 50


def test_appconfig_defaults_match_constants() -> None:
    """Test that AppConfig defaults match module-level constants."""
    config = AppConfig()

    assert config.max_file_size_bytes == DEFAULT_MAX_FILE_SIZE_BYTES
    assert config.max_search_matches == DEFAULT_MAX_SEARCH_MATCHES
    assert config.default_shell_timeout_sec == DEFAULT_SHELL_TIMEOUT_SEC
    assert config.git_cache_ttl_sec == DEFAULT_GIT_CACHE_TTL_SEC
    assert config.git_cache_maxsize == DEFAULT_GIT_CACHE_MAXSIZE


def test_appconfig_defaults() -> None:
    """Test that AppConfig has correct default values."""
    config = AppConfig()

    assert config.max_file_size_bytes == 10 * 1024 * 1024  # 10 MB
    assert config.max_search_matches == 100
    assert config.default_shell_timeout_sec == 900  # 15 minutes
    assert config.git_cache_ttl_sec == 5
    assert config.git_cache_maxsize == 50


def test_appconfig_custom_values() -> None:
    """Test creating AppConfig with custom values."""
    custom_max_file_size = fake.random_int(1, 100) * 1024 * 1024
    custom_max_search = fake.random_int(50, 500)
    custom_timeout = fake.random_int(60, 3600)
    custom_cache_ttl = fake.random_int(1, 60)
    custom_cache_maxsize = fake.random_int(10, 200)

    config = AppConfig(
        max_file_size_bytes=custom_max_file_size,
        max_search_matches=custom_max_search,
        default_shell_timeout_sec=custom_timeout,
        git_cache_ttl_sec=custom_cache_ttl,
        git_cache_maxsize=custom_cache_maxsize,
    )

    assert config.max_file_size_bytes == custom_max_file_size
    assert config.max_search_matches == custom_max_search
    assert config.default_shell_timeout_sec == custom_timeout
    assert config.git_cache_ttl_sec == custom_cache_ttl
    assert config.git_cache_maxsize == custom_cache_maxsize


def test_appconfig_partial_override() -> None:
    """Test creating AppConfig with partial overrides."""
    custom_timeout = 120

    config = AppConfig(default_shell_timeout_sec=custom_timeout)

    # Custom value should be set
    assert config.default_shell_timeout_sec == custom_timeout

    # Other values should be defaults
    assert config.max_file_size_bytes == 10 * 1024 * 1024
    assert config.max_search_matches == 100
    assert config.git_cache_ttl_sec == 5
    assert config.git_cache_maxsize == 50


def test_appconfig_has_repr() -> None:
    """Test that AppConfig has a string representation."""
    config = AppConfig()
    repr_str = repr(config)

    assert isinstance(repr_str, str)
    assert "AppConfig" in repr_str
    assert "max_file_size_bytes" in repr_str


def test_appconfig_equality() -> None:
    """Test AppConfig equality comparison."""
    config1 = AppConfig()
    config2 = AppConfig()
    config3 = AppConfig(max_file_size_bytes=1024)

    assert config1 == config2
    assert config1 != config3


def test_appconfig_is_mutable() -> None:
    """Test that AppConfig instances are mutable (attrs default behavior).

    Note: attrs @attr.define creates mutable classes by default.
    This test documents the current behavior. If immutability is needed,
    use @attr.frozen instead.
    """
    config = AppConfig()

    # attrs @define creates mutable classes by default
    config.max_file_size_bytes = 2048
    assert config.max_file_size_bytes == 2048


def test_appconfig_used_by_deps() -> None:
    """Test that CodingDependencies correctly uses AppConfig."""
    import tempfile
    from pathlib import Path

    from backend.app.deps import CodingDependencies

    with tempfile.TemporaryDirectory() as tmp_dir:
        workspace = Path(tmp_dir)

        # Test default config is created
        deps = CodingDependencies(workspace_root=workspace)
        assert deps.config is not None
        assert isinstance(deps.config, AppConfig)
        assert deps.max_file_size_bytes == 10 * 1024 * 1024

        # Test custom config is used
        custom_config = AppConfig(max_file_size_bytes=5 * 1024 * 1024)
        deps_custom = CodingDependencies(workspace_root=workspace, config=custom_config)
        assert deps_custom.config is custom_config
        assert deps_custom.max_file_size_bytes == 5 * 1024 * 1024


def test_appconfig_values_are_integers() -> None:
    """Test that all config values are integers."""
    config = AppConfig()

    assert isinstance(config.max_file_size_bytes, int)
    assert isinstance(config.max_search_matches, int)
    assert isinstance(config.default_shell_timeout_sec, int)
    assert isinstance(config.git_cache_ttl_sec, int)
    assert isinstance(config.git_cache_maxsize, int)
