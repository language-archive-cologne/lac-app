"""OLAC serializer."""

from __future__ import annotations

from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

from lacos.oaipmh.constants import XSI_NS
from lacos.oaipmh.formats.base import BaseSerializer
from lacos.oaipmh.mappings.olac import OLAC_ENCODING_SCHEMES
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

    def _set_type(self, child: ET.Element, xml_type: str) -> None:
        prefix, name = self._split_tag(xml_type)
        child.set(f"{{{XSI_NS}}}type", ET.QName(self.namespace_map[prefix], name))

    def _append_value(self, parent: ET.Element, tag: str, value: object) -> None:
        child = self._create_element(tag)
        text = str(value)
        if scheme := OLAC_ENCODING_SCHEMES.get(tag):
            xml_type, encode = scheme
            if (encoded := encode(text)) is not None:
                self._set_type(child, xml_type)
                text = encoded
        child.text = text
        parent.append(child)

    def serialize(self, record: Mapping[str, object]) -> ET.Element:
        element = super().serialize(record)
        element.set(
            f"{{{XSI_NS}}}schemaLocation",
            f"{OLAC_NS} http://www.language-archives.org/OLAC/1.1/olac.xsd",
        )
        for field, xml_type in OLAC_TYPED_FIELDS:
            for target, value in field.resolve(record):
                child = self._create_element(target)
                self._set_type(child, xml_type)
                if xml_type.startswith("olac:"):
                    child.set(f"{{{OLAC_NS}}}code", str(value))
                else:
                    child.text = str(value)
                element.append(child)
        return element


def serialize(record: Mapping[str, object]):
    return OLACSerializer().serialize(record)
