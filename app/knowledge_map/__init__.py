"""Knowledge Map backend foundation.

The package intentionally contains persistence primitives only. Generation,
validation, lifecycle hooks, API routes, and curation rules are introduced by
later phases.
"""

from app.config import settings


def is_enabled() -> bool:
    """Return the independent Knowledge Map feature flag."""
    return settings.knowledge_map_enabled


__all__ = ["is_enabled"]
