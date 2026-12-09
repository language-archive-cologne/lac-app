import logging
import uuid as uuid_mod
from pathlib import PurePosixPath
from urllib.parse import unquote

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.http import Http404, HttpResponseRedirect
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework.decorators import api_view, permission_classes, renderer_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from lacos.rest.v2.renderers import API_RENDERERS
from lacos.blam.models.bundle.bundle_structural_info import (
    BundleAdditionalMetadataFile,
    MediaResource,
    OtherResource,
    WrittenResource,
)
from lacos.blam.models.collection.collection_structural_info import (
    CollectionAdditionalMetadataFile,
)
from lacos.rest.v2.access import (
    ensure_metadata_exposed,
    ensure_resource_binary_exposed,
    get_parent_container_or_404,
)
from lacos.explorer.media_utils import guess_source_mime_type
from lacos.rest.v2.resource_links import (
    resource_download_path as _resource_download_path,
    resource_media_type as _resource_media_type,
    resource_stream_path as _resource_stream_path,
    stream_supported as _stream_supported,
)
from lacos.storage.models.s3_resource_location import S3ResourceLocation
from lacos.storage.services.bucket_service import BucketService
from lacos.storage.services.presigned_url_cache_service import PresignedUrlCacheService
from lacos.common.request_utils import get_client_ip

logger = logging.getLogger(__name__)

METADATA_FILE_MODELS = (CollectionAdditionalMetadataFile, BundleAdditionalMetadataFile)
RESOURCE_MODELS = [MediaResource, WrittenResource, OtherResource, *METADATA_FILE_MODELS]
ADDITIONAL_METADATA_DIR = "additional_metadata"


def _find_resource(identifier):
    """Find a resource across all resource types by UUID or file_pid."""
    decoded = unquote(identifier)

    for model in RESOURCE_MODELS:
        try:
            uid = uuid_mod.UUID(decoded)
            return model.objects.get(pk=uid)
        except (ValueError, model.DoesNotExist):
            pass
        if model in METADATA_FILE_MODELS:
            metadata_file = _find_metadata_file_by_handle(model, decoded)
            if metadata_file is not None:
                return metadata_file
            continue
        try:
            return model.objects.get(file_pid=decoded)
        except model.DoesNotExist:
            pass

    raise Http404(f"Resource not found: {identifier}")


def _handle_variants(value: str) -> list[str]:
    """Spellings of one handle: hdl:..., https://hdl.handle.net/..., bare."""
    value = value.strip()
    suffix = None
    if value.startswith("hdl:"):
        suffix = value[4:]
    elif "hdl.handle.net/" in value:
        suffix = value.split("hdl.handle.net/", 1)[1].lstrip("/")
    if not suffix:
        return [value]
    return list(dict.fromkeys([
        value,
        f"hdl:{suffix}",
        f"https://hdl.handle.net/{suffix}",
        f"http://hdl.handle.net/{suffix}",
    ]))


def _find_metadata_file_by_handle(model, handle):
    """Return the current metadata file row for a handle.

    Collection reimports create a new row per import and leave the old rows
    unlinked, so one handle can match many rows. Only rows still listed by a
    collection or bundle count; the most recently created one wins.
    """
    link = "collectionstructuralinfo" if model is CollectionAdditionalMetadataFile else "bundlestructuralinfo"
    return (
        model.objects.filter(file_pid__in=_handle_variants(handle), **{f"{link}__isnull": False})
        .order_by("-created_at")
        .distinct()
        .first()
    )


def _get_s3_location(resource):
    """Find S3 location for a resource."""
    if isinstance(resource, METADATA_FILE_MODELS):
        return _get_metadata_file_location(resource)

    ct = ContentType.objects.get_for_model(resource)
    try:
        return S3ResourceLocation.objects.get(content_type=ct, object_id=resource.id)
    except S3ResourceLocation.DoesNotExist:
        pass

    if resource.file_pid:
        try:
            return S3ResourceLocation.objects.get(resource_pid=resource.file_pid)
        except S3ResourceLocation.DoesNotExist:
            pass

    raise Http404("Resource file not mapped to storage")


def _get_metadata_file_location(resource):
    """Find storage for an additional metadata file, only in metadata folders.

    These files are public, but bundle content is not. The object served must
    therefore be this file and nothing else: an S3 record counts only if it
    belongs to this file (its row, or its handle on the same metadata model)
    and points into an additional_metadata folder. Records of bundle
    resources and guessed content paths never count, since either could land
    on a restricted bundle file. Nothing is written to the database.
    """
    if not _is_safe_file_name(resource.file_name):
        raise Http404("Resource file not mapped to storage")

    ct = ContentType.objects.get_for_model(resource)
    own = Q(object_id=str(resource.id))
    if resource.file_pid:
        # The handle record may still point at an older import of this same
        # file. It qualifies only while it belongs to the same metadata model.
        own |= Q(resource_pid__in=_handle_variants(resource.file_pid))
    for location in S3ResourceLocation.objects.filter(own, content_type=ct):
        if _is_metadata_file_key(location.s3_key, resource.file_name):
            return location

    from lacos.explorer.views.utils.storage import resolve_existing_object
    from lacos.storage.services.resource_mapping_service import ResourceMappingService

    service = ResourceMappingService(skip_bucket_check=True)
    candidates = _metadata_file_candidates(service, resource)
    bucket, key = resolve_existing_object(service, candidates)
    if bucket and key and _is_metadata_file_key(key, resource.file_name):
        return S3ResourceLocation(s3_bucket=bucket, s3_key=key, mime_type=resource.mime_type)

    raise Http404("Resource file not mapped to storage")


def _is_safe_file_name(file_name) -> bool:
    return bool(file_name) and "/" not in file_name and file_name not in {".", ".."}


def _is_metadata_file_key(key, file_name) -> bool:
    if not key:
        return False
    path = PurePosixPath(key)
    return path.name == file_name and path.parent.name == ADDITIONAL_METADATA_DIR


def _metadata_file_candidates(service, resource) -> list[tuple[str, str]]:
    """Storage keys the importers use for additional metadata files."""
    container = get_parent_container_or_404(resource)
    bucket = getattr(container, "import_bucket", None) or service.production_bucket
    import_key = getattr(container, "import_object_key", None)
    if not bucket or not import_key:
        return []

    candidates = []
    base_path = service._get_ocfl_additional_metadata_base_path(import_key)
    if base_path:
        candidates.append((bucket, f"{base_path}{resource.file_name}"))
    parent = PurePosixPath(import_key.rstrip("/")).parent
    candidates.append((bucket, str(parent / ADDITIONAL_METADATA_DIR / resource.file_name)))
    return candidates


def _build_auth_context(request):
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    return f"anon:{get_client_ip(request)}"


def _stream_response_headers(resource) -> dict:
    media_type = _resource_media_type(resource)
    source_mime_type = guess_source_mime_type(
        resource.mime_type,
        resource.file_name,
        media_type,
    )
    return {"ResponseContentType": source_mime_type} if source_mime_type else {}


@extend_schema(
    summary="Get resource metadata",
    description="Returns metadata for a resource (media, written, other, or an additional metadata file of a collection or bundle). Accepts UUID or file PID as identifier.",
    tags=["resources"],
    parameters=[
        OpenApiParameter("identifier", OpenApiTypes.STR, location=OpenApiParameter.PATH, description="Resource UUID or file PID (handle)"),
    ],
)
@api_view(["GET"])
@renderer_classes(API_RENDERERS)
@permission_classes([AllowAny])
def resource_detail(request, identifier):
    resource = _find_resource(identifier)
    get_parent_container_or_404(resource)
    denied_response = ensure_metadata_exposed(request.user, resource)
    if denied_response is not None:
        return denied_response

    data = {
        "@type": type(resource).__name__,
        "uuid": str(resource.id),
        "file_name": resource.file_name,
        "file_pid": resource.file_pid,
        "mime_type": resource.mime_type,
        "content_url": _resource_download_path(resource),
        "download_url": _resource_download_path(resource),
    }
    if _stream_supported(resource):
        data["stream_url"] = _resource_stream_path(resource)
    if hasattr(resource, "file_length") and resource.file_length:
        data["file_length"] = resource.file_length
    if hasattr(resource, "file_description") and resource.file_description:
        data["file_description"] = resource.file_description
    if getattr(resource, "is_metadata_for", None):
        data["is_metadata_for"] = resource.is_metadata_for

    try:
        location = _get_s3_location(resource)
        if location.size_bytes is None and location.pk is not None:
            info = BucketService().get_file_info(location.s3_bucket, location.s3_key)
            if info.get("success") and info.get("file_size"):
                location.size_bytes = info["file_size"]
                location.save(update_fields=["size_bytes"])
        if location.size_bytes is not None:
            data["size_bytes"] = location.size_bytes
    except Exception:
        logger.warning("Could not resolve size_bytes for resource %s", identifier)

    return Response(data)


@extend_schema(
    summary="Get resource content",
    description="Redirects (302) to a presigned S3 URL for the resource file. Requires read access to the parent bundle; collection and bundle additional metadata files are public.",
    tags=["resources"],
    parameters=[
        OpenApiParameter("identifier", OpenApiTypes.STR, location=OpenApiParameter.PATH, description="Resource UUID or file PID (handle)"),
    ],
    responses={302: None, 401: None, 403: None, 404: None},
)
@api_view(["GET"])
@renderer_classes(API_RENDERERS)
@permission_classes([AllowAny])
def resource_content(request, identifier):
    resource = _find_resource(identifier)
    denied_response = ensure_resource_binary_exposed(request, resource)
    if denied_response is not None:
        return denied_response

    location = _get_s3_location(resource)

    cache_service = PresignedUrlCacheService()
    url_data = cache_service.get_download_url(
        bucket=location.s3_bucket,
        key=location.s3_key,
        filename=resource.file_name,
        auth_context=_build_auth_context(request),
    )
    return HttpResponseRedirect(url_data["url"])


@extend_schema(
    summary="Get streamable resource content",
    description="Redirects (302) to a presigned inline URL for audio or video playback. Requires read access to the parent bundle; collection and bundle additional metadata files are public.",
    tags=["resources"],
    parameters=[
        OpenApiParameter("identifier", OpenApiTypes.STR, location=OpenApiParameter.PATH, description="Resource UUID or file PID (handle)"),
    ],
    responses={302: None, 401: None, 403: None, 404: None},
)
@api_view(["GET"])
@renderer_classes(API_RENDERERS)
@permission_classes([AllowAny])
def resource_stream(request, identifier):
    resource = _find_resource(identifier)
    if not _stream_supported(resource):
        raise Http404(f"Streaming not supported for resource: {identifier}")

    denied_response = ensure_resource_binary_exposed(request, resource)
    if denied_response is not None:
        return denied_response

    location = _get_s3_location(resource)

    cache_service = PresignedUrlCacheService()
    url = cache_service.get_presigned_url(
        bucket=location.s3_bucket,
        key=location.s3_key,
        response_headers=_stream_response_headers(resource),
        auth_context=_build_auth_context(request),
    )
    return HttpResponseRedirect(url)
