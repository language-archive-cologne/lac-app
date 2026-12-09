"""Collection re-imports keep additional metadata file rows stable.

API links and storage records point at a metadata file's row id, so a
re-import must update the row matched by handle instead of creating a new one.
"""

import pytest
from django.contrib.contenttypes.models import ContentType

from lacos.blam.mappers.collection.read.collection_importer import CollectionImporter
from lacos.blam.models.collection.collection_structural_info import (
    CollectionAdditionalMetadataFile,
)
from lacos.blam.tests.importer.collection.test_reindex_metadata_update import (
    _build_collection_xml,
)
from lacos.storage.models.s3_resource_location import S3ResourceLocation

SELF_LINK = "hdl:test/coll-amf"
GUIDE = ("guide.pdf", "hdl:11341/AMF-GUIDE", "Guide to the collection")
NOTES = ("notes.txt", "hdl:11341/AMF-NOTES", None)


def _file_xml(file_name, file_pid, description):
    description_xml = f"<FileDescription>{description}</FileDescription>" if description else ""
    return (
        "\n        <CollectionAdditionalMetadataFile>"
        f"<FileName>{file_name}</FileName>"
        f"<FilePID>{file_pid}</FilePID>"
        "<MimeType>application/pdf</MimeType>"
        f"<IsMetadataFor>{SELF_LINK}</IsMetadataFor>"
        f"{description_xml}"
        "</CollectionAdditionalMetadataFile>"
    )


def _xml(*files):
    base = _build_collection_xml(
        self_link=SELF_LINK,
        creator_affiliation="University of Cologne",
        contributor_affiliation=None,
        keyword="ritual",
        location_name="Cologne",
        identical_uri=None,
        license_name="CC-BY-4.0",
        license_identifier="https://creativecommons.org/licenses/by/4.0/",
        rights_holder_name="Test Holder",
        rights_holder_identifier="https://isni.org/isni/000000012146438X",
    )
    marker = "<CollectionStructuralInfo>"
    assert marker in base
    return base.replace(marker, marker + "".join(_file_xml(*f) for f in files), 1)


def _import(xml):
    return CollectionImporter.import_from_xml(xml, update_existing=True)


def _linked_files(collection):
    return {
        f.file_pid: f
        for f in collection.structural_info.get().additional_metadata_files.all()
    }


@pytest.mark.django_db
def test_reimport_keeps_row_and_updates_fields():
    collection = _import(_xml(GUIDE))
    original = _linked_files(collection)[GUIDE[1]]

    renamed = ("guide-v2.pdf", GUIDE[1], "Updated guide")
    collection = _import(_xml(renamed))

    current = _linked_files(collection)[GUIDE[1]]
    assert current.pk == original.pk
    assert current.file_name == "guide-v2.pdf"
    assert current.file_description == "Updated guide"
    assert CollectionAdditionalMetadataFile.objects.filter(file_pid=GUIDE[1]).count() == 1


@pytest.mark.django_db
def test_repeated_reimport_creates_no_rows():
    for _ in range(3):
        _import(_xml(GUIDE, NOTES))

    assert CollectionAdditionalMetadataFile.objects.count() == 2


@pytest.mark.django_db
def test_dropped_file_is_deleted_with_its_storage_record():
    collection = _import(_xml(GUIDE, NOTES))
    notes = _linked_files(collection)[NOTES[1]]
    S3ResourceLocation.objects.create(
        resource_pid=NOTES[1],
        s3_bucket="lacos-production",
        s3_key="c/v1/metadata/additional_metadata/notes.txt",
        content_type=ContentType.objects.get_for_model(notes),
        object_id=notes.id,
    )

    collection = _import(_xml(GUIDE))

    assert set(_linked_files(collection)) == {GUIDE[1]}
    assert not CollectionAdditionalMetadataFile.objects.filter(pk=notes.pk).exists()
    assert not S3ResourceLocation.objects.filter(resource_pid=NOTES[1]).exists()


@pytest.mark.django_db
def test_removing_all_files_clears_them():
    _import(_xml(GUIDE))

    collection = _import(_xml())

    assert _linked_files(collection) == {}
    assert not CollectionAdditionalMetadataFile.objects.exists()
