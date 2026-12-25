"""Shared pytest fixtures and configuration."""
from __future__ import annotations

import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run all async tests with asyncio (not trio)."""
    return "asyncio"
