"""Application configuration.

This module provides centralized configuration for the Fast-Fiona application.
All timeouts, limits, and constants are defined here as a single source of truth.
"""

from __future__ import annotations

import attr


@attr.define
class AppConfig:
    """Central configuration for Fast-Fiona application.

    All timeouts, limits, and constants defined here.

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
    max_file_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_search_matches: int = 100

    # Shell execution
    default_shell_timeout_sec: int = 900  # 15 minutes

    # Git caching (used at module import time for global cache)
    git_cache_ttl_sec: int = 5
    git_cache_maxsize: int = 50
