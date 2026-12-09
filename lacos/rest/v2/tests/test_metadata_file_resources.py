"""Additional metadata files through the v2 resource endpoints.

These files are public by policy, while bundle content stays restricted.
The tests pin both halves: the public file is reachable without login, and
nothing on that path can hand out a restricted bundle object instead.
"""

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from django.contrib.contenttypes.models import ContentType

from lacos.blam.models.bundle.bundle_structural_info import (
    BundleAdditionalMetadataFile,
    BundleResources,
    MediaResource,
)
from lacos.blam.models.collection.collection_structural_info import (
    CollectionAdditionalMetadataFile,
    CollectionStructuralInfo,
)
from lacos.storage.models.s3_resource_location import S3ResourceLocation

RESTRICTED = [{"agentClass": "foaf:Person", "agent": "urn:test:someone-else", "mode": ["acl:Read"]}]
COLLECTION_IMPORT_KEY = "COL1/v1/metadata/COL1.xml"
COLLECTION_PDF_KEY = "COL1/v1/metadata/additional_metadata/guide.pdf"


def _register(obj, key, bucket="lacos-production", pid=None):
    return S3ResourceLocation.objects.create(
        resource_pid=pid,
        s3_bucket=bucket,
        s3_key=key,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.id,
    )


def _missing(*_args, **_kwargs):
    raise ClientError({"Error": {"Code": "404"}}, "HeadObject")


@pytest.fixture
def collection_pdf(collection_with_metadata, store_acl):
    store_acl(collection_with_metadata, RESTRICTED)
    collection_with_metadata.import_bucket = "lacos-production"
    collection_with_metadata.import_object_key = COLLECTION_IMPORT_KEY
    collection_with_metadata.save()
    pdf = CollectionAdditionalMetadataFile.objects.create(
        file_name="guide.pdf",
        file_pid="hdl:11341/0000-0000-0000-43E1",
        mime_type="application/pdf",
        is_metadata_for="hdl:11341/0000-0000-0000-COL1",
    )
    info = CollectionStructuralInfo.objects.create(collection=collection_with_metadata)
    info.additional_metadata_files.add(pdf)
    return pdf


@pytest.fixture
def restricted_bundle_pdf(bundle_with_metadata, store_acl):
    store_acl(bundle_with_metadata, RESTRICTED)
    pdf = BundleAdditionalMetadataFile.objects.create(
        file_name="consent.pdf",
        file_pid="hdl:11341/0000-0000-0000-BAMF",
        mime_type="application/pdf",
        is_metadata_for="hdl:11341/0000-0000-0000-BDL1",
    )
    bundle_with_metadata.structural_info.first().additional_metadata_files.add(pdf)
    return pdf


@pytest.fixture
def s3_client():
    service = MagicMock()
    service.production_bucket = "lacos-production"
    service._get_ocfl_additional_metadata_base_path.side_effect = (
        lambda key: key.split("/v1/")[0] + "/v1/metadata/additional_metadata/" if key else None
    )
    with patch(
        "lacos.storage.services.resource_mapping_service.ResourceMappingService",
        return_value=service,
    ):
        yield service.s3_client


@pytest.fixture
def presign():
    with patch("lacos.rest.v2.views.resources.PresignedUrlCacheService") as cache_cls:
        cache_cls.return_value.get_download_url.return_value = {"url": "https://s3.example.com/signed"}
        yield cache_cls.return_value.get_download_url


@pytest.mark.django_db
class TestMetadataFileDetail:
    def test_found_by_handle(self, api_client, collection_pdf):
        response = api_client.get(f"/api/v2/resources/{collection_pdf.file_pid}/")

        assert response.status_code == 200
        data = response.json()
        assert data["@type"] == "CollectionAdditionalMetadataFile"
        assert data["uuid"] == str(collection_pdf.id)
        assert data["content_url"] == f"/api/v2/resources/{collection_pdf.id}/content/"
        assert data["is_metadata_for"] == "hdl:11341/0000-0000-0000-COL1"

    @pytest.mark.parametrize(
        "handle",
        [
            "hdl:11341/0000-0000-0000-43E1",
            "https://hdl.handle.net/11341/0000-0000-0000-43E1",
        ],
    )
    def test_handle_spellings(self, api_client, collection_pdf, handle):
        response = api_client.get(f"/api/v2/resources/{handle}/")

        assert response.status_code == 200
        assert response.json()["uuid"] == str(collection_pdf.id)

    def test_handle_after_reimport_picks_the_linked_row(self, api_client, collection_pdf):
        """Reimports leave unlinked rows with the same handle behind."""
        for _ in range(2):
            CollectionAdditionalMetadataFile.objects.create(
                file_name="guide.pdf",
                file_pid=collection_pdf.file_pid,
                mime_type="application/pdf",
            )

        response = api_client.get(f"/api/v2/resources/{collection_pdf.file_pid}/")

        assert response.status_code == 200
        assert response.json()["uuid"] == str(collection_pdf.id)

    def test_handle_of_unlinked_rows_only_is_not_found(self, api_client, db):
        CollectionAdditionalMetadataFile.objects.create(
            file_name="old.pdf", file_pid="hdl:11341/OLD", mime_type="application/pdf"
        )

        assert api_client.get("/api/v2/resources/hdl:11341/OLD/").status_code == 404

    def test_orphan_is_not_found(self, api_client, db):
        orphan = CollectionAdditionalMetadataFile.objects.create(
            file_name="lost.pdf", file_pid="hdl:11341/LOST", mime_type="application/pdf"
        )

        assert api_client.get(f"/api/v2/resources/{orphan.id}/").status_code == 404
        assert api_client.get(f"/api/v2/resources/{orphan.id}/content/").status_code == 404


@pytest.mark.django_db
class TestMetadataFileContent:
    def test_registered_location_is_public(self, api_client, collection_pdf, presign):
        _register(collection_pdf, COLLECTION_PDF_KEY, pid=collection_pdf.file_pid)

        response = api_client.get(f"/api/v2/resources/{collection_pdf.id}/content/")

        assert response.status_code == 302
        assert presign.call_args.kwargs["key"] == COLLECTION_PDF_KEY

    def test_download_by_handle(self, api_client, collection_pdf, presign):
        _register(collection_pdf, COLLECTION_PDF_KEY, pid=collection_pdf.file_pid)

        response = api_client.get(f"/api/v2/resources/{collection_pdf.file_pid}/content/")

        assert response.status_code == 302
        assert presign.call_args.kwargs["key"] == COLLECTION_PDF_KEY

    def test_handle_record_from_older_import_is_used(
        self, api_client, collection_pdf, presign, s3_client
    ):
        """The storage record may still point at the row of a previous import."""
        old_row = CollectionAdditionalMetadataFile.objects.create(
            file_name="guide.pdf", file_pid=collection_pdf.file_pid, mime_type="application/pdf"
        )
        _register(old_row, COLLECTION_PDF_KEY, pid=collection_pdf.file_pid)
        s3_client.head_object.side_effect = _missing

        response = api_client.get(f"/api/v2/resources/{collection_pdf.id}/content/")

        assert response.status_code == 302
        assert presign.call_args.kwargs["key"] == COLLECTION_PDF_KEY

    def test_bundle_metadata_file_is_public_in_restricted_bundle(
        self, api_client, restricted_bundle_pdf, presign
    ):
        key = "BDL1/v1/metadata/additional_metadata/consent.pdf"
        _register(restricted_bundle_pdf, key)

        response = api_client.get(f"/api/v2/resources/{restricted_bundle_pdf.id}/content/")

        assert response.status_code == 302
        assert presign.call_args.kwargs["key"] == key

    def test_unregistered_file_found_in_metadata_folder(
        self, api_client, collection_pdf, presign, s3_client
    ):
        response = api_client.get(f"/api/v2/resources/{collection_pdf.id}/content/")

        assert response.status_code == 302
        assert presign.call_args.kwargs["key"] == COLLECTION_PDF_KEY
        assert not S3ResourceLocation.objects.exists()

    def test_restricted_bundle_resource_stays_closed(self, api_client, restricted_bundle_pdf):
        resource = MediaResource.objects.create(
            file_name="secret.wav", file_pid="hdl:11341/SECRET", mime_type="audio/x-wav"
        )
        BundleResources.objects.create(
            bundle=restricted_bundle_pdf.bundlestructuralinfo_set.first().bundle
        ).bundle_media_resources.add(resource)
        _register(resource, "BDL1/v1/content/secret.wav", pid=resource.file_pid)

        assert api_client.get(f"/api/v2/resources/{resource.id}/content/").status_code == 401

    def test_location_outside_metadata_folder_is_ignored(
        self, api_client, restricted_bundle_pdf, presign, s3_client
    ):
        """A mis-registered row must never turn a public file into a content leak."""
        _register(restricted_bundle_pdf, "BDL1/v1/content/consent.pdf")
        s3_client.head_object.side_effect = _missing

        response = api_client.get(f"/api/v2/resources/{restricted_bundle_pdf.id}/content/")

        assert response.status_code == 404
        presign.assert_not_called()

    def test_location_of_another_record_with_same_handle_is_ignored(
        self, api_client, restricted_bundle_pdf, presign, s3_client
    ):
        """A handle shared with a bundle resource must not resolve to its object."""
        restricted_bundle_pdf.file_pid = "hdl:11341/SHARED"
        restricted_bundle_pdf.save()
        resource = MediaResource.objects.create(
            file_name="consent.pdf", file_pid="hdl:11341/SHARED", mime_type="application/pdf"
        )
        _register(resource, "BDL1/v1/content/consent.pdf", pid="hdl:11341/SHARED")
        s3_client.head_object.side_effect = _missing

        response = api_client.get(f"/api/v2/resources/{restricted_bundle_pdf.id}/content/")

        assert response.status_code == 404
        presign.assert_not_called()

    def test_file_name_with_path_is_rejected(self, api_client, collection_pdf, presign, s3_client):
        collection_pdf.file_name = "../../BDL1/v1/content/secret.wav"
        collection_pdf.save()

        response = api_client.get(f"/api/v2/resources/{collection_pdf.id}/content/")

        assert response.status_code == 404
        presign.assert_not_called()
        s3_client.head_object.assert_not_called()


@pytest.mark.django_db
class TestCollectionResponseLinks:
    def test_metadata_files_carry_uuid_and_links(self, api_client, collection_pdf):
        collection = collection_pdf.collectionstructuralinfo_set.first().collection

        response = api_client.get(f"/api/v2/collections/{collection.id}/")

        assert response.status_code == 200
        info = response.json()["CollectionStructuralInfo"]
        file = info["AdditionalMetadataFiles"]["AdditionalMetadataFile"][0]
        assert file["uuid"] == str(collection_pdf.id)
        assert file["metadata_url"] == f"/api/v2/resources/{collection_pdf.id}/"
        assert file["content_url"] == f"/api/v2/resources/{collection_pdf.id}/content/"

    def test_bundle_metadata_files_carry_uuid_and_links(self, api_client, restricted_bundle_pdf):
        bundle = restricted_bundle_pdf.bundlestructuralinfo_set.first().bundle

        response = api_client.get(f"/api/v2/bundles/{bundle.id}/")

        assert response.status_code == 200
        info = response.json()["BundleStructuralInfo"]
        file = info["AdditionalMetadataFiles"]["AdditionalMetadataFile"][0]
        assert file["uuid"] == str(restricted_bundle_pdf.id)
        assert file["content_url"] == f"/api/v2/resources/{restricted_bundle_pdf.id}/content/"
