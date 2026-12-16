"""Resana Core Platform API: the only way this product reaches identity, organisations,
notifications, files and documents, AI and billing.

``Platform`` is the shared async client (:class:`shafaf_common.platform.CoreClient`);
:class:`~shafaf_api.platform.fake.FakePlatform` replaces it in tests and standalone runs
(``SHAFAF_PLATFORM_MODE=fake``).
"""

from fastapi import Request

from shafaf_common.platform import CoreClient as Platform
from shafaf_common.platform import CoreError, CoreUnavailable


def get_platform(request: Request) -> Platform:
    platform: Platform = request.app.state.platform
    return platform


__all__ = ["CoreError", "CoreUnavailable", "Platform", "get_platform"]
