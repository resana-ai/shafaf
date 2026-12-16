"""Every table of the ``shafaf_api`` schema; importing this module registers them on ``Base``."""

from shafaf_api.models import (
    content,
    contributions,
    employer,
    moderation,
    platform,
    public,
    reports,
    stats,
)

__all__ = [
    "content",
    "contributions",
    "employer",
    "moderation",
    "platform",
    "public",
    "reports",
    "stats",
]
