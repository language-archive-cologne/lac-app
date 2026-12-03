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


@pytest.mark.parametrize("verb", ["GetRecord", "ListRecords"])
def test_oai_response_uses_typed_olac_metadata(rf, verb):
    record = {
        "identifier": "oai:lac.uni-koeln.de:test/olac",
        "datestamp": "2026-01-01T00:00:00Z",
        "metadata": serialize(
            {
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
    type_attr = f"{{{NS['xsi']}}}type"
    code_attr = f"{{{NS['olac']}}}code"

    languages = metadata.findall("dc:language", namespaces=NS)
    assert [element.get(code_attr) for element in languages] == ["gaq", "eng"]
    assert [element.get(type_attr) for element in languages] == ["olac:language"] * 2
    assert prefixes["olac"] == NS["olac"]
    assert metadata.find("olac:language", namespaces=NS) is None

    dataset, linguistic_type = metadata.findall("dc:type", namespaces=NS)
    assert dataset.text == "Dataset"
    assert dataset.get(type_attr) == "dcterms:DCMIType"
    assert prefixes["dcterms"] == NS["dcterms"]
    assert linguistic_type.get(code_attr) == "primary_text"
    assert linguistic_type.get(type_attr) == "olac:linguistic-type"
    assert metadata.find("olac:linguistic-type", namespaces=NS) is None

    *subjects, field = metadata.findall("dc:subject", namespaces=NS)
    assert [element.text for element in subjects] == ["Gta'", "English"]
    assert field.get(code_attr) == "language_documentation"
    assert field.get(type_attr) == "olac:linguistic-field"
    assert metadata.find("olac:linguistic-field", namespaces=NS) is None
