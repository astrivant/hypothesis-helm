"""
Verify explicit repository routing preserves caller-owned process configuration.
"""

from __future__ import annotations

from hypothesis_helm.execution.runtime.git import repository_environment


def test_repository_environment_preserves_transport_and_source() -> None:
    """
    Clear hook selectors while preserving global trust, transport and empty values.

    Returns:
        None: The source mapping remains intact and only repository-local inputs disappear.
    """
    source = {
        "PATH": "/usr/bin:/bin",
        "GIT_DIR": "/synthetic/parent/.git",
        "GIT_WORK_TREE": "/synthetic/parent",
        "GIT_INDEX_FILE": "/synthetic/parent/.git/index",
        "GIT_CONFIG": "/synthetic/parent/.git/config",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.bare",
        "GIT_CONFIG_VALUE_0": "true",
        "GIT_CONFIG_PARAMETERS": "'core.bare'='true'",
        "GIT_SSH_COMMAND": "ssh -o ServerAliveInterval=30",
        "GIT_CONFIG_GLOBAL": "/synthetic/global-config",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "SSH_AUTH_SOCK": "",
        "HTTPS_PROXY": "",
    }
    original = dict(source)
    result = repository_environment(source)
    assert result == {
        key: value
        for key, value in source.items()
        if key
        in {
            "PATH",
            "GIT_SSH_COMMAND",
            "GIT_CONFIG_GLOBAL",
            "GIT_CONFIG_NOSYSTEM",
            "GIT_TERMINAL_PROMPT",
            "SSH_AUTH_SOCK",
            "HTTPS_PROXY",
        }
    }
    assert source == original
