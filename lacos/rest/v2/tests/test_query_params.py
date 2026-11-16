import uuid

import pytest
from django.http import QueryDict
from rest_framework.exceptions import ValidationError

from lacos.rest.v2.query_params import parse_uuid_param


class TestParseUuidParam:
    def test_absent_returns_none(self):
        assert parse_uuid_param(QueryDict(""), "collection") is None

    def test_empty_returns_none(self):
        assert parse_uuid_param(QueryDict("collection="), "collection") is None

    def test_valid_returns_uuid(self):
        value = "019d0101-61c6-7fc0-8d11-e273bd1ad13e"
        result = parse_uuid_param(QueryDict(f"collection={value}"), "collection")
        assert result == uuid.UUID(value)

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
        ],
    )
    def test_malformed_raises_validation_error_keyed_by_name(self, value):
        query = QueryDict(mutable=True)
        query["collection"] = value
        with pytest.raises(ValidationError) as exc_info:
            parse_uuid_param(query, "collection")
        assert "collection" in exc_info.value.detail
