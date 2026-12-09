"""Response renderers for the v2 REST API."""

from rest_framework.renderers import JSONRenderer


class JsonLdRenderer(JSONRenderer):
    """Render JSON with the JSON-LD media type."""

    media_type = "application/ld+json"
    format = "jsonld"


# JSON-LD is the default; clients may request plain JSON via
# ``Accept: application/json`` or ``?format=json``. No HTML renderer, so
# browsers receive the JSON document rather than the browsable API page.
API_RENDERERS = [JsonLdRenderer, JSONRenderer]
