from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework.decorators import api_view, permission_classes, renderer_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from lacos.rest.v2.renderers import API_RENDERERS
from lacos.blam.models.bundle.bundle_repository import Bundle
from lacos.rest.v2.access import ensure_metadata_exposed, filter_exposed_bundles
from lacos.blam.serializers.jsonld import BLAM_CONTEXT
from lacos.rest.v2.query_params import (
    build_next_url,
    parse_list_params,
    parse_identifier_param,
)
from lacos.rest.v2.resolvers import resolve_identifier
from lacos.rest.v2.serializers.bundles import (
    serialize_bundle_detail,
    serialize_bundle_list_item,
)

BUNDLE_DETAIL_PREFETCH = (
    "resources",
    "resources__bundle_media_resources",
    "resources__bundle_written_resources",
    "resources__bundle_written_resources__annotations",
    "resources__bundle_other_resources",
)


@extend_schema(
    summary="List bundles",
    description="Returns a paginated list of BLAM bundles with JSON-LD context. Optionally filter by collection UUID or handle.",
    tags=["bundles"],
    parameters=[
        OpenApiParameter(
            "collection",
            OpenApiTypes.STR,
            description="Filter by parent collection UUID or handle (e.g. hdl:11341/0000-0000-0000-43E0)",
        ),
        OpenApiParameter("search", OpenApiTypes.STR, description="Full-text search query"),
        OpenApiParameter("ordering", OpenApiTypes.STR, description="Field to order by (prefix with - for descending)", default="-created_at"),
        OpenApiParameter("limit", OpenApiTypes.INT, description="Page size (max 100)", default=10),
        OpenApiParameter("offset", OpenApiTypes.INT, description="Number of items to skip", default=0),
    ],
)
@api_view(["GET"])
@renderer_classes(API_RENDERERS)
@permission_classes([AllowAny])
def bundle_list(request):
    qs = Bundle.objects.prefetch_related(
        "general_info__keywords",
        "general_info__object_languages",
        "administrative_info",
        "structural_info__is_member_of_collection__general_info",
    ).all()
    qs = filter_exposed_bundles(request.user, qs, channel="api")

    collection = parse_identifier_param(request.query_params, "collection")
    if collection is not None and collection.uuid_value is not None:
        qs = qs.filter(structural_info__is_member_of_collection__id=collection.uuid_value)
    elif collection is not None:
        qs = qs.filter(structural_info__is_member_of_collection__identifier=collection.handle)

    search = request.query_params.get("search")
    if search:
        qs = qs.filter(search_vector=search)

    params = parse_list_params(
        request.query_params,
        allowed_ordering={"identifier", "-identifier", "created_at", "-created_at"},
    )
    qs = qs.order_by(params.ordering)

    total = qs.count()
    page = list(qs[params.offset : params.offset + params.limit])

    results = [serialize_bundle_list_item(b) for b in page]

    next_url = build_next_url(
        request.query_params,
        limit=params.limit,
        offset=params.offset,
        total=total,
    )

    return Response(
        {
            "@context": BLAM_CONTEXT,
            "count": total,
            "next": next_url,
            "results": results,
        },
    )


@extend_schema(
    summary="Get bundle detail",
    description=(
        "Returns full JSON-LD metadata for a single bundle. Accepts UUID or handle as identifier. "
        "BundleStructuralInfo.BundleResources lists the bundle's MediaResource, WrittenResource and "
        "OtherResource entries, each with its FilePID, uuid and the /api/v2/resources/ URLs "
        "for metadata, content and (audio/video) streaming."
    ),
    tags=["bundles"],
    parameters=[
        OpenApiParameter("identifier", OpenApiTypes.STR, location=OpenApiParameter.PATH, description="Bundle UUID or handle"),
    ],
)
@api_view(["GET"])
@renderer_classes(API_RENDERERS)
@permission_classes([AllowAny])
def bundle_detail(request, identifier):
    bundle = resolve_identifier(Bundle.objects.prefetch_related(*BUNDLE_DETAIL_PREFETCH), identifier)
    denied_response = ensure_metadata_exposed(request.user, bundle)
    if denied_response is not None:
        return denied_response
    data = serialize_bundle_detail(bundle)
    return Response(data)
