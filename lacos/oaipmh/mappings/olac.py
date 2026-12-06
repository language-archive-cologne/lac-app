"""OLAC mapping rules."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

from lacos.oaipmh.identifiers import HANDLE_SCHEME_PREFIX

from .base import FieldMap

_CALENDAR_DATE = re.compile(r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?")
_HANDLE = re.compile(r"[0-9]+(?:\.[0-9]+)*/[^?#/][^?#]*")
_WEB_URL = URLValidator(schemes=["http", "https"])
_INVALID_URI_CHAR = re.compile(
    r"[^A-Za-z0-9:/?#\[\]@!$&'()*+,;=._~%-]|%(?![0-9A-Fa-f]{2})",
)
_DECIMAL = r"[+-]?[0-9]+(?:\.[0-9]+)?"
_DCMI_POINT = re.compile(rf"\s*east=({_DECIMAL});\s*north=({_DECIMAL})\s*")
_LAT_LON = re.compile(rf"\s*({_DECIMAL})\s*,\s*({_DECIMAL})\s*")
_MAX_LATITUDE = 90
_MAX_LONGITUDE = 180


def _calendar_date(value: str) -> str | None:
    """Check the calendar date forms of W3CDTF without changing precision."""
    match = _CALENDAR_DATE.fullmatch(value)
    if match is None:
        return None
    try:
        date(*(int(part) for part in match.groups(default="01")))
    except ValueError:
        return None
    return value


def _identifier_url(value: str) -> str | None:
    """Recognize actionable identifiers without making network requests."""
    if value.startswith(HANDLE_SCHEME_PREFIX):
        handle = value.removeprefix(HANDLE_SCHEME_PREFIX)
        if not _HANDLE.fullmatch(handle):
            return None
        value = f"https://hdl.handle.net/{handle}"

    if _INVALID_URI_CHAR.search(value):
        return None
    try:
        _WEB_URL(value)
        # urlsplit validates the port range only when the port is accessed.
        _ = urlsplit(value).port
    except (ValidationError, ValueError):
        return None
    return value


def _coverage_point(value: str) -> str | None:
    """Encode explicit coordinates, not place names, as a DCMI Point."""
    if point := _DCMI_POINT.fullmatch(value):
        longitude, latitude = point.groups()
    elif coordinates := _LAT_LON.fullmatch(value):
        latitude, longitude = coordinates.groups()
    else:
        return None
    if (
        Decimal(latitude).copy_abs() > _MAX_LATITUDE
        or Decimal(longitude).copy_abs() > _MAX_LONGITUDE
    ):
        return None
    return f"east={longitude}; north={latitude}"


# The OLAC Metadata Advisor counts typed coverage as a third Precision scheme.
OLAC_ENCODING_SCHEMES = {
    "dc:date": ("dcterms:W3CDTF", _calendar_date),
    "dc:identifier": ("dcterms:URI", _identifier_url),
    "dc:coverage": ("dcterms:Point", _coverage_point),
}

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
