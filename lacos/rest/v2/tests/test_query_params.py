import uuid

import pytest
from django.http import QueryDict
from rest_framework.exceptions import ValidationError

from lacos.rest.v2.query_params import parse_identifier_param


class TestParseIdentifierParam:
    def test_absent_returns_none(self):
        assert parse_identifier_param(QueryDict(""), "collection") is None

    def test_empty_returns_none(self):
        assert parse_identifier_param(QueryDict("collection="), "collection") is None

    def test_uuid(self):
        value = "019d0101-61c6-7fc0-8d11-e273bd1ad13e"
        result = parse_identifier_param(QueryDict(f"collection={value}"), "collection")
        assert result.uuid_value == uuid.UUID(value)
        assert result.handle is None

    def test_handle(self):
        query = QueryDict(mutable=True)
        query["collection"] = "hdl:11341/0000-0000-0000-43E0"
        result = parse_identifier_param(query, "collection")
        assert result.handle == "hdl:11341/0000-0000-0000-43E0"
        assert result.uuid_value is None

    @pytest.mark.parametrize(
        "value",
        [
            # The value from the 2026-11-15 production error: one extra group.
            "019d0101-61c6-7fc0-80d1-8d11-e273bd1ad13e",
            "not-a-uuid",
            "1",
            "019d0101-61c6-7fc0-8d11-e273bd1ad13",
            "019d0101-61c6-7fc0-8d11-e273bd1ad13g",
            "' OR 1=1 --",
            "hdl:",
            "11341/0000-0000-0000-43E0",
        ],
    )
    def test_malformed_raises_validation_error_keyed_by_name(self, value):
        query = QueryDict(mutable=True)
        query["collection"] = value
        with pytest.raises(ValidationError) as exc_info:
            parse_identifier_param(query, "collection")
        assert "collection" in exc_info.value.detail
