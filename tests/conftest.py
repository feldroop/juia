"""Shared test configuration: keep global knobs isolated between tests."""

from typing import TYPE_CHECKING

import pytest

from juia import config

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(autouse=True)
def _reset_config() -> Iterator[None]:
    """Restore the built-in configuration before and after every test."""
    config.reset()
    yield
    config.reset()
