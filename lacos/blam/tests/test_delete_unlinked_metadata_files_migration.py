"""Data migration 0022 removes metadata file rows left by old re-imports."""

import importlib

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType

from lacos.blam.models.collection.collection_repository import Collection
from lacos.blam.models.collection.collection_structural_info import (
    CollectionAdditionalMetadataFile,
    CollectionStructuralInfo,
)
from lacos.storage.models.s3_resource_location import S3ResourceLocation

migration = importlib.import_module(
    "lacos.blam.migrations.0022_delete_unlinked_collection_metadata_files"
)
PID = "hdl:11341/0000-0000-0000-43E1"


def _file():
    return CollectionAdditionalMetadataFile.objects.create(
        file_name="guide.pdf", file_pid=PID, mime_type="application/pdf"
    )


def _location(obj, pid=None, key="c/v1/metadata/additional_metadata/guide.pdf"):
    return S3ResourceLocation.objects.create(
        resource_pid=pid,
        s3_bucket="lacos-production",
        s3_key=key,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.id,
    )


@pytest.mark.django_db
def test_keeps_linked_row_and_moves_record_of_old_row_to_it():
    old_rows = [_file(), _file()]
    linked = _file()
    info = CollectionStructuralInfo.objects.create(collection=Collection.objects.create(identifier="hdl:x/c"))
    info.additional_metadata_files.add(linked)
    record = _location(old_rows[0], pid=PID)

    migration.delete_unlinked_rows(apps, None)

    assert list(CollectionAdditionalMetadataFile.objects.all()) == [linked]
    record.refresh_from_db()
    assert record.object_id == str(linked.id)


@pytest.mark.django_db
def test_drops_record_when_linked_row_already_has_one():
    old_row = _file()
    linked = _file()
    info = CollectionStructuralInfo.objects.create(collection=Collection.objects.create(identifier="hdl:x/c"))
    info.additional_metadata_files.add(linked)
    old_record = _location(old_row, pid=PID)
    own_record = _location(linked, key="c/v1/metadata/additional_metadata/guide-own.pdf")

    migration.delete_unlinked_rows(apps, None)

    assert not S3ResourceLocation.objects.filter(pk=old_record.pk).exists()
    assert S3ResourceLocation.objects.filter(pk=own_record.pk).exists()


@pytest.mark.django_db
def test_deletes_fully_orphaned_handle_with_its_record():
    orphan = _file()
    _location(orphan, pid=PID)

    migration.delete_unlinked_rows(apps, None)

    assert not CollectionAdditionalMetadataFile.objects.exists()
    assert not S3ResourceLocation.objects.exists()
