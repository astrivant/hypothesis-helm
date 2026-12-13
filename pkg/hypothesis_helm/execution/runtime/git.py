"""
Keep explicitly selected Git repositories independent of inherited hook routing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from hypothesis_helm.execution.runtime.processes import Processes

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ("repository_environment",)


def repository_environment(source: Mapping[str, str]) -> dict[str, str]:
    """
    Copy caller settings while clearing Git's repository-local selectors.

    Query the installed Git executable for its supported selector names. The
    discovery process receives ordinary process settings; the returned child
    snapshot retains credential helpers, SSH transport and global trust settings.

    Args:
        source (Mapping[str, str]): Central environment snapshot or explicit fixture inputs.

    Returns:
        dict[str, str]: Independent settings for an explicitly selected repository.

    Raises:
        ValueError: Git fails to enumerate repository-local environment variables.
    """
    probe = {key: value for key, value in source.items() if not key.startswith("GIT_")}
    result = Processes().run(
        ["git", "rev-parse", "--local-env-vars"],
        env=probe,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if result.returncode:
        raise ValueError("Git repository environment discovery failed")
    # Indexed command-line configuration belongs to the calling operation too.
    selectors = set(result.stdout.splitlines()) | {"GIT_CONFIG", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"}
    return {
        key: value for key, value in source.items() if key not in selectors and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }
