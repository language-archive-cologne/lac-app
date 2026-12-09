from typing import Any
from django.db import transaction
from lacos.blam.models.collection.collection_structural_info import (
    CollectionStructuralInfo,
    CollectionAdditionalMetadataFile,
    CollectionMember,
)
from lacos.blam.models.collection.collection_repository import Collection


@transaction.atomic
def import_structural_info(cmd_data: Any, collection: Collection) -> CollectionStructuralInfo:
    """
    Import structural info from a BLAM collection repository schema to Django models.
    
    This function extracts structural metadata from the BLAM collection repository schema
    and converts it to Django model representations, including related models for
    additional metadata files.
    
    The entire import process is wrapped in a database transaction to ensure atomicity.
    If any part of the import fails, all database changes will be rolled back.
    
    Args:
        cmd_data: The parsed BLAM collection data containing structural info.
        collection: The Collection instance to attach this structural info to.
        
    Returns:
        A fully populated CollectionStructuralInfo instance with all related objects.
    """
    # Extract the structural info section from the schema
    structural_info_schema = cmd_data.components.blam_collection_repository_v1_2.collection_structural_info
    
    structural_info, _created = CollectionStructuralInfo.objects.get_or_create(collection=collection)

    # Replace declared members so re-imports stay in sync with the metadata.
    structural_info.members.all().delete()

    # Always sync, so files dropped from the metadata are removed as well.
    import_additional_metadata_files(structural_info, structural_info_schema)

    # Import declared collection members (bundles) from CollectionHasCollectionMember.
    collection_members = getattr(structural_info_schema, 'collection_members', None)
    if collection_members and collection_members.collection_has_collection_member:
        import_collection_members(structural_info, collection_members)

    return structural_info


def import_additional_metadata_files(structural_info: CollectionStructuralInfo, structural_info_schema) -> None:
    """
    Sync the collection's additional metadata files with the schema.

    A file keeps its row across re-imports, matched by its handle (FilePID).
    The row id is what API links and storage records point at, so a re-import
    must update the row in place rather than create a new one. Files no
    longer declared are unlinked, and deleted once no structural info lists
    them.

    Args:
        structural_info: The CollectionStructuralInfo instance to sync.
        structural_info_schema: The structural info section of the BLAM collection repository schema.
    """
    declared = getattr(structural_info_schema, 'collection_additional_metadata_file', None) or []
    existing: dict[str, CollectionAdditionalMetadataFile] = {}
    for metadata_file in structural_info.additional_metadata_files.order_by('created_at'):
        existing.setdefault(metadata_file.file_pid, metadata_file)

    keep: list[CollectionAdditionalMetadataFile] = []
    for metadata_file_schema in declared:
        fields = {
            'file_name': metadata_file_schema.file_name,
            'mime_type': metadata_file_schema.mime_type,
            'is_metadata_for': metadata_file_schema.is_metadata_for,
            'file_description': getattr(metadata_file_schema, 'file_description', None),
        }
        metadata_file = existing.pop(metadata_file_schema.file_pid, None)
        if metadata_file is None:
            metadata_file = CollectionAdditionalMetadataFile.objects.create(
                file_pid=metadata_file_schema.file_pid, **fields
            )
        else:
            for name, value in fields.items():
                setattr(metadata_file, name, value)
            metadata_file.save()
        keep.append(metadata_file)

    stale = list(structural_info.additional_metadata_files.exclude(pk__in=[f.pk for f in keep]))
    structural_info.additional_metadata_files.set(keep)
    _delete_unlinked_metadata_files([f.pk for f in stale])


def _delete_unlinked_metadata_files(ids) -> None:
    """Delete metadata file rows no structural info lists, with their storage records."""
    from django.contrib.contenttypes.models import ContentType

    from lacos.storage.models.s3_resource_location import S3ResourceLocation

    unlinked = CollectionAdditionalMetadataFile.objects.filter(
        pk__in=ids, collectionstructuralinfo__isnull=True
    )
    unlinked_ids = [str(pk) for pk in unlinked.values_list('pk', flat=True)]
    if not unlinked_ids:
        return
    S3ResourceLocation.objects.filter(
        content_type=ContentType.objects.get_for_model(CollectionAdditionalMetadataFile),
        object_id__in=unlinked_ids,
    ).delete()
    CollectionAdditionalMetadataFile.objects.filter(pk__in=unlinked_ids).delete()


def import_collection_members(structural_info: CollectionStructuralInfo, collection_members_schema) -> None:
    """Persist declared collection members from ``CollectionHasCollectionMember``.

    Members are stored as their declared identifier (typically a bundle handle)
    regardless of whether the bundle's content has been imported into the active
    archive, so referenced-but-absent bundles remain auditable.

    Args:
        structural_info: The CollectionStructuralInfo instance to attach members to.
        collection_members_schema: The ``CollectionMembers`` section of the schema.
    """
    for member_schema in collection_members_schema.collection_has_collection_member:
        identifier_value = (member_schema.value or "").strip()
        if not identifier_value:
            continue
        identifier_type = (
            member_schema.identifier_type.value
            if member_schema.identifier_type is not None
            else ""
        )
        CollectionMember.objects.get_or_create(
            structural_info=structural_info,
            identifier_value=identifier_value,
            defaults={"identifier_type": identifier_type},
        )
