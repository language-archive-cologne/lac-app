from io import BytesIO
from xml.etree import ElementTree as ET

import pytest

from lacos.oaipmh.formats.olac import serialize
from lacos.oaipmh.response_builder import render_get_record
from lacos.oaipmh.response_builder import render_list_records

NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "olac": "http://www.language-archives.org/OLAC/1.1/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "xsi": "http://www.w3.org/2001/XMLSchema-instance",
}


XSI_TYPE = f"{{{NS['xsi']}}}type"


@pytest.mark.parametrize(
    ("verb", "local_id", "metadata_fields", "identifier_url"),
    [
        pytest.param(
            "GetRecord",
            "11341/collection",
            {
                "CollectionID": "hdl:11341/collection",
                "AvailabilityDate": "2024-02-29",
                "CollectionGeoLocation": "-16.5, -65.5",
            },
            "https://hdl.handle.net/11341/collection",
            id="collection",
        ),
        pytest.param(
            "ListRecords",
            "11341/bundle",
            {
                "CollectionID": "https://hdl.handle.net/11341/bundle",
                "BundleID": "https://hdl.handle.net/11341/bundle",
                "AvailabilityDate": "2026-01-01",
                "CollectionGeoLocation": "east=-65.5; north=-16.5",
            },
            "https://hdl.handle.net/11341/bundle",
            id="bundle",
        ),
    ],
)
def test_oai_response_uses_typed_olac_metadata(
    rf,
    verb,
    local_id,
    metadata_fields,
    identifier_url,
):
    record = {
        "identifier": f"oai:lac.uni-koeln.de:{local_id}",
        "datestamp": "2026-01-01T00:00:00Z",
        "metadata": serialize(
            {
                **metadata_fields,
                "ObjectLanguageISO639-3Code": ["gaq", "eng", ""],
                "ObjectLanguageName": ["Gta'", "English"],
            },
        ),
    }
    request = rf.get("/oai/", {"verb": verb, "metadataPrefix": "olac"})
    if verb == "GetRecord":
        response = render_get_record(request, record)
    else:
        response = render_list_records(request, [record])

    # The response contains only data from this test.
    document = ET.iterparse(BytesIO(response.content), events=("start-ns",))  # noqa: S314
    prefixes = dict(binding for _, binding in document)
    root = document.root
    metadata = root.find(".//oai:metadata/olac:olac", namespaces=NS)
    assert metadata is not None
    assert metadata.get(f"{{{NS['xsi']}}}schemaLocation")
    code_attr = f"{{{NS['olac']}}}code"

    for tag, scheme, value in [
        ("dc:date", "dcterms:W3CDTF", metadata_fields["AvailabilityDate"]),
        ("dc:identifier", "dcterms:URI", identifier_url),
        ("dc:coverage", "dcterms:Point", "east=-65.5; north=-16.5"),
    ]:
        (child,) = metadata.findall(tag, namespaces=NS)
        assert child.text == value
        assert child.get(XSI_TYPE) == scheme
        assert child.get(code_attr) is None
    assert (
        root.findtext(".//oai:header/oai:identifier", namespaces=NS)
        == record["identifier"]
    )

    languages = metadata.findall("dc:language", namespaces=NS)
    assert [element.get(code_attr) for element in languages] == ["gaq", "eng"]
    assert [element.get(XSI_TYPE) for element in languages] == ["olac:language"] * 2
    assert prefixes["olac"] == NS["olac"]
    assert metadata.find("olac:language", namespaces=NS) is None

    dataset, linguistic_type = metadata.findall("dc:type", namespaces=NS)
    assert dataset.text == "Dataset"
    assert dataset.get(XSI_TYPE) == "dcterms:DCMIType"
    assert prefixes["dcterms"] == NS["dcterms"]
    assert linguistic_type.get(code_attr) == "primary_text"
    assert linguistic_type.get(XSI_TYPE) == "olac:linguistic-type"
    assert metadata.find("olac:linguistic-type", namespaces=NS) is None

    *subjects, field = metadata.findall("dc:subject", namespaces=NS)
    assert [element.text for element in subjects] == ["Gta'", "English"]
    assert field.get(code_attr) == "language_documentation"
    assert field.get(XSI_TYPE) == "olac:linguistic-field"
    assert metadata.find("olac:linguistic-field", namespaces=NS) is None


@pytest.mark.parametrize(
    ("source", "tag", "values", "types"),
    [
        pytest.param(
            "AvailabilityDate",
            "dc:date",
            ["not dated", "2025-02-29", "20240229", " 2024-02-29 ", "2024", "2024-02"],
            [None, None, None, None, "dcterms:W3CDTF", "dcterms:W3CDTF"],
            id="dates",
        ),
        pytest.param(
            "CollectionID",
            "dc:identifier",
            [
                "object-123",
                "hdl:11341/",
                "hdl:11341/id#fragment",
                "https:///missing-host",
                "https://example.net:65536/id",
                "urn:isbn:123",
                "https://example.net/with space",
                "https://example.net/bad%escape",
                "https://example.net/a%2Fb?x=1&y=2",
            ],
            [None] * 8 + ["dcterms:URI"],
            id="identifiers",
        ),
        pytest.param(
            "CollectionGeoLocation",
            "dc:coverage",
            ["Bolivia", "-91, 20", "east=181; north=0", "NaN, 0"],
            [None, None, None, None],
            id="coverage",
        ),
    ],
)
def test_olac_keeps_nonqualifying_values_as_plain_text(source, tag, values, types):
    xml = ET.tostring(serialize({source: [None, "", *values]}))
    children = ET.fromstring(xml).findall(tag, namespaces=NS)  # noqa: S314
    assert [child.text for child in children] == values
    assert [child.get(XSI_TYPE) for child in children] == types
