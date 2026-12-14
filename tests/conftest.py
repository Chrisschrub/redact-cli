"""Shared pytest fixtures."""

from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def tmp_path():
    """Drop-in replacement for the built-in ``tmp_path`` fixture.

    pytest builds its test directories from a numbered folder plus a ``<name>current``
    symlink. Deleting that symlink needs privileges a plain Windows account does not
    have, so a fully green run still exits with status 1 during teardown. Going through
    ``TemporaryDirectory`` skips the numbering and the symlink altogether.
    """
    with TemporaryDirectory() as path:
        yield Path(path)
