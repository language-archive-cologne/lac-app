"""OLAC serializer."""

from __future__ import annotations

from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

from lacos.oaipmh.constants import XSI_NS
from lacos.oaipmh.formats.base import BaseSerializer
from lacos.oaipmh.mappings.olac import OLAC_FIELD_MAP
from lacos.oaipmh.mappings.olac import OLAC_TYPED_FIELDS

if TYPE_CHECKING:
    from collections.abc import Mapping

OLAC_NS = "http://www.language-archives.org/OLAC/1.1/"
DC_NS = "http://purl.org/dc/elements/1.1/"
DCTERMS_NS = "http://purl.org/dc/terms/"


class OLACSerializer(BaseSerializer):
    prefix = "olac"
    root_tag = "olac:olac"
    namespace_map = {
        "olac": OLAC_NS,
        "dc": DC_NS,
        "dcterms": DCTERMS_NS,
        "xsi": XSI_NS,
    }
    field_map = OLAC_FIELD_MAP

    def serialize(self, record: Mapping[str, object]) -> ET.Element:
        element = super().serialize(record)
        element.set(
            f"{{{XSI_NS}}}schemaLocation",
            f"{OLAC_NS} http://www.language-archives.org/OLAC/1.1/olac.xsd",
        )
        for field, xml_type in OLAC_TYPED_FIELDS:
            prefix, name = self._split_tag(xml_type)
            qualified_type = ET.QName(self.namespace_map[prefix], name)
            for target, value in field.resolve(record):
                child = self._create_element(target)
                child.set(f"{{{XSI_NS}}}type", qualified_type)
                if prefix == "olac":
                    child.set(f"{{{OLAC_NS}}}code", str(value))
                else:
                    child.text = str(value)
                element.append(child)
        return element


def serialize(record: Mapping[str, object]):
    return OLACSerializer().serialize(record)
