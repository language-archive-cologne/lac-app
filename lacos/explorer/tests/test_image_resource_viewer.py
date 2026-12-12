"""Regression tests for cross-origin image previews from S3 (CORP + nosniff)."""

from http import HTTPStatus

import pytest
from django.urls import reverse

from lacos.blam.models.bundle.bundle_repository import Bundle
from lacos.blam.models.bundle.bundle_structural_info import BundleResources
from lacos.blam.models.bundle.bundle_structural_info import BundleStructuralInfo
from lacos.blam.models.bundle.bundle_structural_info import MediaResource
from lacos.blam.models.collection.collection_repository import Collection
from lacos.blam.models.collection.collection_structural_info import (
    CollectionAdditionalMetadataFile,
)
from lacos.blam.models.collection.collection_structural_info import (
    CollectionStructuralInfo,
)
from lacos.users.tests.factories import UserFactory


class _DummyResourceService:
    def generate_presigned_url(self, _bucket, _key, response_headers=None):
        if response_headers and "ResponseContentDisposition" in response_headers:
            return "https://example.test/download"
        return "https://example.test/preview"


@pytest.mark.django_db
def test_bundle_image_viewer_uses_crossorigin_and_response_content_type(
    client,
    monkeypatch,
):
    client.force_login(UserFactory(is_superuser=True))
    collection = Collection.objects.create(identifier="hdl:test/collection-img-bundle")
    bundle = Bundle.objects.create(identifier="hdl:test/bundle-img-viewer")
    BundleStructuralInfo.objects.create(
        bundle=bundle,
        is_member_of_collection=collection,
    )
    resources = BundleResources.objects.create(bundle=bundle)
    image = MediaResource.objects.create(
        file_pid="hdl:11341/K-TEST-IMAG-VIEW-2222-AAAA",
        file_name="Nothofagus_dombeyi.jpg",
        mime_type="image/jpeg",
    )
    resources.bundle_media_resources.add(image)

    captured_headers = []

    def fake_resolve(_service, _resource, _bundle, _collection, response_headers=None):
        captured_headers.append(response_headers)
        return {
            "bucket": "lacos-ocfl-production",
            "key": "zaghawa/b/v2/content/Nothofagus_dombeyi.jpg",
            "url": "https://rdsp.example/preview.jpg?response-content-type=image%2Fjpeg",
        }

    monkeypatch.setattr(
        "lacos.explorer.views.bundles.ResourceMappingService",
        lambda *_args, **_kwargs: _DummyResourceService(),
    )
    monkeypatch.setattr(
        "lacos.explorer.views.bundles.resolve_resource_to_presigned",
        fake_resolve,
    )

    response = client.get(
        reverse(
            "explorer:resource_access_by_handle",
            kwargs={"handle": bundle.identifier, "resource_pid": image.file_pid},
        ),
    )

    assert response.status_code == HTTPStatus.OK
    assert captured_headers == [{"ResponseContentType": "image/jpeg"}]
    html = response.content.decode("utf-8")
    assert 'data-viewer-type="image"' in html
    assert 'crossorigin="anonymous"' in html
    assert "https://rdsp.example/preview.jpg" in html


@pytest.mark.django_db
def test_collection_image_viewer_uses_crossorigin_and_response_content_type(
    client,
    monkeypatch,
):
    client.force_login(UserFactory(is_superuser=True))
    collection = Collection.objects.create(identifier="hdl:test/collection-img-meta")
    structural_info = CollectionStructuralInfo.objects.create(collection=collection)
    image = CollectionAdditionalMetadataFile.objects.create(
        file_pid="hdl:11341/K-TEST-COLL-IMAG-2222-AAAA",
        file_name="cover_photo.jpg",
        mime_type="application/octet-stream",
    )
    structural_info.additional_metadata_files.add(image)

    captured_headers = []

    def fake_resolve(_service, _metadata_file, _collection, response_headers=None):
        captured_headers.append(response_headers)
        return {
            "bucket": "lacos-ocfl-production",
            "key": "collection/extensions/lac-metadata/cover_photo.jpg",
            "url": "https://rdsp.example/cover.jpg?response-content-type=image%2Fjpeg",
        }

    monkeypatch.setattr(
        "lacos.explorer.views.collections.ResourceMappingService",
        lambda *_args, **_kwargs: _DummyResourceService(),
    )
    monkeypatch.setattr(
        "lacos.explorer.views.collections.resolve_collection_metadata_to_presigned",
        fake_resolve,
    )

    response = client.get(
        reverse(
            "explorer:collection_resource_by_handle",
            kwargs={"handle": collection.identifier, "resource_id": image.file_pid},
        ),
    )

    assert response.status_code == HTTPStatus.OK
    assert captured_headers == [{"ResponseContentType": "image/jpeg"}]
    html = response.content.decode("utf-8")
    assert 'data-viewer-type="image"' in html
    assert 'crossorigin="anonymous"' in html
