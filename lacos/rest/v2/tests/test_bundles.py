import pytest
from django.contrib.auth.models import Group

from lacos.storage.permissions import COLLECTION_MANAGER_GROUP_NAME
from lacos.storage.constants import WAC_AUTHENTICATED_AGENT
from lacos.storage.services.exposure_policy_service import ExposurePolicyService
from lacos.users.models import CollectionManagerAssignment


def _assign_collection_manager(user, collection) -> None:
    group = Group.objects.get_or_create(name=COLLECTION_MANAGER_GROUP_NAME)[0]
    user.groups.add(group)
    CollectionManagerAssignment.objects.create(user=user, collection=collection)


@pytest.mark.django_db
class TestBundleList:
    def test_list_returns_200(self, api_client):
        response = api_client.get("/api/v2/bundles/")
        assert response.status_code == 200

    def test_filter_by_collection(self, api_client, bundle_with_metadata, store_acl):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        col = bundle_with_metadata.structural_info.first().is_member_of_collection
        response = api_client.get(f"/api/v2/bundles/?collection={col.id}")
        assert response.status_code == 200
        assert response.json()["count"] >= 1

    @pytest.mark.parametrize(
        "collection",
        [
            "019d0101-61c6-7fc0-80d1-8d11-e273bd1ad13e",
            "not-a-uuid",
            "1",
        ],
    )
    def test_invalid_collection_returns_400(self, api_client, collection):
        response = api_client.get(f"/api/v2/bundles/?collection={collection}")
        assert response.status_code == 400
        assert "collection" in response.json()

    def test_filter_by_collection_excludes_other_collections(
        self, api_client, bundle_with_metadata, collection, store_acl
    ):
        other_bundle = type(bundle_with_metadata).objects.create(
            identifier="hdl:11341/0000-0000-0000-OTHER-BDL"
        )
        structural_info = bundle_with_metadata.structural_info.first()
        type(structural_info).objects.create(
            bundle=other_bundle, is_member_of_collection=collection
        )
        for bundle in (bundle_with_metadata, other_bundle):
            store_acl(bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        target = structural_info.is_member_of_collection
        response = api_client.get(f"/api/v2/bundles/?collection={target.id}")

        assert response.status_code == 200
        assert response.json()["count"] == 1
        assert len(response.json()["results"]) == 1

        unfiltered = api_client.get("/api/v2/bundles/")
        assert unfiltered.json()["count"] == 2

    def test_filter_by_collection_handle(
        self, api_client, bundle_with_metadata, collection, store_acl
    ):
        other_bundle = type(bundle_with_metadata).objects.create(
            identifier="hdl:11341/0000-0000-0000-OTHER-BDL"
        )
        structural_info = bundle_with_metadata.structural_info.first()
        type(structural_info).objects.create(
            bundle=other_bundle, is_member_of_collection=collection
        )
        for bundle in (bundle_with_metadata, other_bundle):
            store_acl(bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        target = structural_info.is_member_of_collection
        for value in (target.identifier, target.identifier.replace(":", "%3A").replace("/", "%2F")):
            response = api_client.get(f"/api/v2/bundles/?collection={value}")

            assert response.status_code == 200, value
            results = response.json()["results"]
            assert [r["uuid"] for r in results] == [str(bundle_with_metadata.id)], value

    def test_unknown_collection_handle_returns_empty_list(
        self, api_client, bundle_with_metadata, store_acl
    ):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        response = api_client.get("/api/v2/bundles/?collection=hdl:11341/0000-0000-0000-NONE")
        assert response.status_code == 200
        assert response.json()["count"] == 0

    def test_unknown_collection_returns_empty_list(
        self, api_client, bundle_with_metadata, store_acl
    ):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        response = api_client.get(
            "/api/v2/bundles/?collection=00000000-0000-0000-0000-000000000000"
        )
        assert response.status_code == 200
        assert response.json()["count"] == 0

    def test_empty_collection_param_is_ignored(
        self, api_client, bundle_with_metadata, store_acl
    ):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        response = api_client.get("/api/v2/bundles/?collection=")
        assert response.status_code == 200
        assert response.json()["count"] == 1

    def test_invalid_limit_returns_400(self, api_client):
        response = api_client.get("/api/v2/bundles/?limit=abc")
        assert response.status_code == 400

    def test_negative_offset_returns_400(self, api_client):
        response = api_client.get("/api/v2/bundles/?offset=-1")
        assert response.status_code == 400

    def test_invalid_ordering_returns_400(self, api_client):
        response = api_client.get("/api/v2/bundles/?ordering=does_not_exist")
        assert response.status_code == 400

    def test_list_includes_restricted_bundles_for_anonymous(
        self,
        api_client,
        bundle_with_metadata,
        store_acl,
    ):
        public_bundle = bundle_with_metadata
        restricted_bundle = type(bundle_with_metadata).objects.create(
            identifier="hdl:11341/0000-0000-0000-PRIVATE-BDL"
        )
        structural_info = public_bundle.structural_info.first()
        type(structural_info).objects.create(
            bundle=restricted_bundle,
            is_member_of_collection=structural_info.is_member_of_collection,
        )

        store_acl(public_bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        store_acl(
            restricted_bundle,
            [{"agentClass": "foaf:Person", "agent": "urn:test:allowed", "mode": ["acl:Read"]}],
        )

        data = api_client.get("/api/v2/bundles/").json()
        result_ids = {item["uuid"] for item in data["results"]}

        assert str(public_bundle.id) in result_ids
        assert str(restricted_bundle.id) in result_ids

    def test_list_includes_restricted_bundle_for_assigned_manager(
        self,
        api_client,
        bundle_with_metadata,
        store_acl,
        user,
    ):
        store_acl(
            bundle_with_metadata,
            [{"agentClass": "foaf:Person", "agent": "urn:test:allowed", "mode": ["acl:Read"]}],
        )
        collection = bundle_with_metadata.structural_info.first().is_member_of_collection
        _assign_collection_manager(user, collection)

        api_client.force_authenticate(user=user)
        data = api_client.get("/api/v2/bundles/").json()
        result_ids = {item["uuid"] for item in data["results"]}

        assert str(bundle_with_metadata.id) in result_ids

    def test_list_obeys_exposure_policy_bundle_filter(
        self,
        api_client,
        bundle_with_metadata,
        monkeypatch,
    ):
        def _filter_bundle_queryset(self, user, queryset, *, channel):
            assert channel == "api"
            return queryset.exclude(pk=bundle_with_metadata.pk)

        monkeypatch.setattr(
            ExposurePolicyService,
            "filter_bundle_queryset",
            _filter_bundle_queryset,
        )

        data = api_client.get("/api/v2/bundles/").json()
        result_ids = {item["uuid"] for item in data["results"]}

        assert str(bundle_with_metadata.id) not in result_ids

    def test_list_paginates_without_losing_total_count(
        self,
        api_client,
        bundle_with_metadata,
        store_acl,
    ):
        public_bundle = bundle_with_metadata
        second_bundle = type(bundle_with_metadata).objects.create(
            identifier="hdl:11341/0000-0000-0000-PAGINATED-BDL",
        )
        structural_info = public_bundle.structural_info.first()
        type(structural_info).objects.create(
            bundle=second_bundle,
            is_member_of_collection=structural_info.is_member_of_collection,
        )
        store_acl(public_bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        store_acl(second_bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        data = api_client.get("/api/v2/bundles/?limit=1").json()

        assert data["count"] >= 2
        assert len(data["results"]) == 1


@pytest.mark.django_db
class TestBundleDetail:
    def test_detail_by_uuid(self, api_client, bundle_with_metadata, store_acl):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        response = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/")
        assert response.status_code == 200

    def test_detail_contains_blam_jsonld(self, api_client, bundle_with_metadata, store_acl):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])
        data = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/").json()
        assert data["@type"] == "BLAMBundleRepository"

    def test_detail_not_found(self, api_client):
        response = api_client.get("/api/v2/bundles/nonexistent/")
        assert response.status_code == 404

    def test_detail_exposes_restricted_metadata_anonymously(self, api_client, bundle_with_metadata, store_acl):
        store_acl(
            bundle_with_metadata,
            [{"agentClass": "foaf:Person", "agent": "urn:test:someone-else", "mode": ["acl:Read"]}],
        )
        response = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/")
        assert response.status_code == 200

    def test_detail_allows_authenticated_agent(self, api_client, bundle_with_metadata, store_acl, user):
        store_acl(bundle_with_metadata, [{"agentClass": WAC_AUTHENTICATED_AGENT, "mode": ["acl:Read"]}])
        api_client.force_authenticate(user=user)
        response = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/")
        assert response.status_code == 200

    def test_detail_allows_assigned_collection_manager(self, api_client, bundle_with_metadata, store_acl, user):
        store_acl(
            bundle_with_metadata,
            [{"agentClass": "foaf:Person", "agent": "urn:test:allowed", "mode": ["acl:Read"]}],
        )
        collection = bundle_with_metadata.structural_info.first().is_member_of_collection
        _assign_collection_manager(user, collection)

        api_client.force_authenticate(user=user)
        response = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/")

        assert response.status_code == 200


@pytest.fixture
def bundle_with_resources(bundle_with_metadata):
    from lacos.blam.models.bundle.bundle_structural_info import (
        BundleResources,
        MediaResource,
        OtherResource,
        WrittenResource,
        WrittenResourceAnnotation,
    )

    video = MediaResource.objects.create(
        file_name="session.mp4",
        file_pid="hdl:11341/0000-0000-0000-RES1",
        mime_type="video/mp4",
        file_length="00:10:00",
    )
    eaf = WrittenResource.objects.create(
        file_name="session.eaf",
        file_pid="hdl:11341/0000-0000-0000-RES2",
        mime_type="text/x-eaf+xml",
        file_description="ELAN transcription",
    )
    WrittenResourceAnnotation.objects.create(
        written_resource=eaf,
        is_annotation_of="hdl:11341/0000-0000-0000-RES1",
    )
    photo = OtherResource.objects.create(
        file_name="consent.pdf",
        file_pid="hdl:11341/0000-0000-0000-RES3",
        mime_type="application/pdf",
    )
    resources = BundleResources.objects.create(bundle=bundle_with_metadata)
    resources.bundle_media_resources.add(video)
    resources.bundle_written_resources.add(eaf)
    resources.bundle_other_resources.add(photo)
    return bundle_with_metadata, video, eaf, photo


@pytest.mark.django_db
class TestBundleDetailResources:
    def test_detail_lists_resources_with_identifiers(self, api_client, bundle_with_resources, store_acl):
        bundle, video, eaf, photo = bundle_with_resources
        store_acl(bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        data = api_client.get(f"/api/v2/bundles/{bundle.id}/").json()
        resources = data["BundleStructuralInfo"]["BundleResources"]

        assert resources["MediaResource"] == [
            {
                "FileName": "session.mp4",
                "FilePID": "hdl:11341/0000-0000-0000-RES1",
                "MimeType": "video/mp4",
                "FileLength": "00:10:00",
                "uuid": str(video.id),
                "metadata_url": f"/api/v2/resources/{video.id}/",
                "content_url": f"/api/v2/resources/{video.id}/content/",
                "stream_url": f"/api/v2/resources/{video.id}/stream/",
            }
        ]
        assert resources["WrittenResource"] == [
            {
                "FileName": "session.eaf",
                "FilePID": "hdl:11341/0000-0000-0000-RES2",
                "MimeType": "text/x-eaf+xml",
                "FileDescription": "ELAN transcription",
                "IsAnnotationOf": ["hdl:11341/0000-0000-0000-RES1"],
                "uuid": str(eaf.id),
                "metadata_url": f"/api/v2/resources/{eaf.id}/",
                "content_url": f"/api/v2/resources/{eaf.id}/content/",
            }
        ]
        assert resources["OtherResource"][0]["uuid"] == str(photo.id)
        assert "stream_url" not in resources["OtherResource"][0]

    def test_detail_by_handle_lists_resources(self, api_client, bundle_with_resources, store_acl):
        bundle, video, _, _ = bundle_with_resources
        store_acl(bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        data = api_client.get("/api/v2/bundles/hdl:11341/0000-0000-0000-BDL1/").json()

        media = data["BundleStructuralInfo"]["BundleResources"]["MediaResource"]
        assert [r["uuid"] for r in media] == [str(video.id)]

    def test_listed_resource_uuid_resolves(self, api_client, bundle_with_resources, store_acl):
        bundle, _, eaf, _ = bundle_with_resources
        store_acl(bundle, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        data = api_client.get(f"/api/v2/bundles/{bundle.id}/").json()
        written = data["BundleStructuralInfo"]["BundleResources"]["WrittenResource"][0]
        detail = api_client.get(written["metadata_url"])

        assert detail.status_code == 200
        assert detail.json()["file_pid"] == eaf.file_pid

    def test_detail_without_resources_omits_block(self, api_client, bundle_with_metadata, store_acl):
        store_acl(bundle_with_metadata, [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}])

        data = api_client.get(f"/api/v2/bundles/{bundle_with_metadata.id}/").json()

        assert "BundleResources" not in data["BundleStructuralInfo"]
