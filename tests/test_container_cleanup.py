"""Cleanup failure must not turn a successful smoke into false delivery evidence."""

import subprocess
from types import SimpleNamespace

import pytest

from scripts.container_smoke import remove_owned_container


@pytest.mark.parametrize("failure", ["exit", "timeout", "oserror"])
def test_cleanup_failure_blocks_success_and_preserves_prior_failure(monkeypatch, failure):
    def remove(command, **kwargs):
        assert command == ["docker", "rm", "--force", "owned-test-container"]
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, 30)
        if failure == "oserror":
            raise OSError("daemon unavailable")
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr("scripts.container_smoke.subprocess.run", remove)
    with pytest.raises(RuntimeError, match="cleanup failed"):
        remove_owned_container("owned-test-container")
    original = ValueError("original prediction failure")
    remove_owned_container("owned-test-container", original)
    assert str(original) == "original prediction failure"
    assert "cleanup also failed" in original.__notes__[0]
