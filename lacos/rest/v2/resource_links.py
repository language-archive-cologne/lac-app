"""API v2 identifiers and URLs for bundle resources."""

from lacos.explorer.media_utils import determine_media_type


def resource_media_type(resource) -> str | None:
    return determine_media_type(resource.mime_type, resource.file_name)


def stream_supported(resource) -> bool:
    return resource_media_type(resource) in {"audio", "video"}


def resource_detail_path(resource) -> str:
    return f"/api/v2/resources/{resource.id}/"


def resource_download_path(resource) -> str:
    return f"/api/v2/resources/{resource.id}/content/"


def resource_stream_path(resource) -> str:
    return f"/api/v2/resources/{resource.id}/stream/"


def resource_api_links(resource) -> dict:
    """Return the UUID and API URLs used to fetch a resource."""
    data = {
        "uuid": str(resource.id),
        "metadata_url": resource_detail_path(resource),
        "content_url": resource_download_path(resource),
    }
    if stream_supported(resource):
        data["stream_url"] = resource_stream_path(resource)
    return data
