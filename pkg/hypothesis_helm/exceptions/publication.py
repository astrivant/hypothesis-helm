"""
Classify generated-output publication failures and retryable branch advances.
"""

from __future__ import annotations

__all__ = ("ConcurrentUpdate", "PublicationError")


class PublicationError(RuntimeError):
    """
    Identify an invalid tree, failed API operation or unverified commit.
    """


class ConcurrentUpdate(PublicationError):
    """
    Identify a branch advance that requires a fresh generated-only merge.
    """
