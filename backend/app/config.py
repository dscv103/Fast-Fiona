"""Application configuration.

This module provides centralized configuration for the Fast-Fiona application.
All timeouts, limits, and constants are defined here as a single source of truth.
"""

from __future__ import annotations

import attr

# Class-level default constants (used for import-time defaults in other modules)
DEFAULT_MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
DEFAULT_MAX_SEARCH_MATCHES = 100
DEFAULT_SHELL_TIMEOUT_SEC = 900  # 15 minutes
DEFAULT_GIT_CACHE_TTL_SEC = 5
DEFAULT_GIT_CACHE_MAXSIZE = 50


@attr.define
class AppConfig:
    """Central configuration for Fast-Fiona application.

    All timeouts, limits, and constants defined here.

    Class-level constants are available for import-time defaults:
    - DEFAULT_MAX_FILE_SIZE_BYTES
    - DEFAULT_MAX_SEARCH_MATCHES
    - DEFAULT_SHELL_TIMEOUT_SEC
    - DEFAULT_GIT_CACHE_TTL_SEC
    - DEFAULT_GIT_CACHE_MAXSIZE

    Instance attributes allow per-instance override:

    Attributes:
        max_file_size_bytes: Maximum file size for read operations (default: 10MB)
        max_search_matches: Maximum number of matches for file search (default: 100)
        default_shell_timeout_sec: Default timeout for shell commands (default: 15 minutes)
        git_cache_ttl_sec: TTL for git status cache in seconds (default: 5).
            Note: Used at module import time for global cache initialization.
        git_cache_maxsize: Maximum number of entries in git status cache (default: 50).
            Note: Used at module import time for global cache initialization.
    """

    # File operation limits
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES
    max_search_matches: int = DEFAULT_MAX_SEARCH_MATCHES

    # Shell execution
    default_shell_timeout_sec: int = DEFAULT_SHELL_TIMEOUT_SEC

    # Git caching (used at module import time for global cache)
    git_cache_ttl_sec: int = DEFAULT_GIT_CACHE_TTL_SEC
    git_cache_maxsize: int = DEFAULT_GIT_CACHE_MAXSIZE
