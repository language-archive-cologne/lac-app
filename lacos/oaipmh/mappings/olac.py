"""OLAC mapping rules."""

from __future__ import annotations

from .base import FieldMap

OLAC_FIELD_MAP = (
    FieldMap(targets=("dc:title",), source="CollectionDisplayTitle"),
    FieldMap(targets=("dc:creator",), source="CollectionCreator"),
    FieldMap(targets=("dc:subject",), source="ObjectLanguageName"),
    FieldMap(targets=("dc:description",), source="CollectionDescription"),
    FieldMap(targets=("dc:date",), source="AvailabilityDate"),
    FieldMap(targets=("dc:format",), constant="audio-visual"),
    FieldMap(targets=("dc:identifier",), source="CollectionID"),
    FieldMap(targets=("dc:coverage",), source="CollectionGeoLocation"),
    FieldMap(targets=("dc:rights",), source="LicenseIdentifier"),
    FieldMap(targets=("dcterms:rightsHolder",), source="RightsHolder"),
)

OLAC_TYPED_FIELDS = (
    (FieldMap(targets=("dc:type",), constant="Dataset"), "dcterms:DCMIType"),
    (
        FieldMap(targets=("dc:language",), source="ObjectLanguageISO639-3Code"),
        "olac:language",
    ),
    (
        FieldMap(targets=("dc:subject",), constant="language_documentation"),
        "olac:linguistic-field",
    ),
    (FieldMap(targets=("dc:type",), constant="primary_text"), "olac:linguistic-type"),
)
