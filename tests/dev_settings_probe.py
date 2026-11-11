"""Print the effective dev settings as JSON for tests/test_dev_static_settings.py."""

import json

import django
from django.conf import settings

django.setup()

print(  # noqa: T201
    json.dumps(
        {
            "debug": settings.DEBUG,
            "segment_links_local": settings.SEGMENT_LINKS_LOCAL,
            "middleware": settings.MIDDLEWARE[:2],
            "whitenoise_count": settings.MIDDLEWARE.count(
                "whitenoise.middleware.WhiteNoiseMiddleware",
            ),
        },
    ),
)
