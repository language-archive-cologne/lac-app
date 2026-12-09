import json

import pytest

BROWSER_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"


def _detail_urls(collection, bundle, resource):
    return [
        "/api/v2/collections/",
        f"/api/v2/collections/{collection.id}/",
        "/api/v2/bundles/",
        f"/api/v2/bundles/{bundle.id}/",
        f"/api/v2/resources/{resource.id}/",
    ]


@pytest.fixture
def public_tree(collection_with_metadata, bundle_with_metadata, media_resource, store_acl):
    public = [{"agentClass": "foaf:Agent", "mode": ["acl:Read"]}]
    store_acl(collection_with_metadata, public)
    store_acl(bundle_with_metadata, public)
    return collection_with_metadata, bundle_with_metadata, media_resource


@pytest.mark.django_db
class TestApiRenderers:
    def test_browser_accept_gets_jsonld_not_html(self, api_client, public_tree):
        for url in _detail_urls(*public_tree):
            response = api_client.get(url, HTTP_ACCEPT=BROWSER_ACCEPT)

            assert response.status_code == 200, url
            assert response["Content-Type"].startswith("application/ld+json"), url
            json.loads(response.content)

    def test_default_is_jsonld(self, api_client, public_tree):
        for url in _detail_urls(*public_tree):
            response = api_client.get(url)

            assert response["Content-Type"].startswith("application/ld+json"), url

    def test_accept_jsonld_is_honoured(self, api_client, public_tree):
        for url in _detail_urls(*public_tree):
            response = api_client.get(url, HTTP_ACCEPT="application/ld+json")

            assert response.status_code == 200, url
            assert response["Content-Type"].startswith("application/ld+json"), url

    def test_accept_json_returns_plain_json(self, api_client, public_tree):
        for url in _detail_urls(*public_tree):
            response = api_client.get(url, HTTP_ACCEPT="application/json")

            assert response.status_code == 200, url
            assert response["Content-Type"].startswith("application/json"), url
            json.loads(response.content)

    def test_format_json_query_param(self, api_client, public_tree):
        _, bundle, _ = public_tree
        response = api_client.get(f"/api/v2/bundles/{bundle.id}/?format=json")

        assert response.status_code == 200
        assert response["Content-Type"].startswith("application/json")

    def test_errors_are_json_for_browsers(self, api_client):
        response = api_client.get("/api/v2/bundles/nonexistent/", HTTP_ACCEPT=BROWSER_ACCEPT)

        assert response.status_code == 404
        assert "html" not in response["Content-Type"]
