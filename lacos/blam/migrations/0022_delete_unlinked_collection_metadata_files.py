"""Remove collection additional metadata file rows left behind by re-imports.

Before the importer matched files by handle, every collection re-import
created a fresh row per file and only unlinked the previous ones. This
deletes those unlinked rows. A storage record that still points at a
removed row is moved to the linked row with the same handle, or deleted
when no such row exists.
"""

from django.db import migrations


def delete_unlinked_rows(apps, schema_editor):
    MetadataFile = apps.get_model("blam", "CollectionAdditionalMetadataFile")
    ContentType = apps.get_model("contenttypes", "ContentType")
    S3ResourceLocation = apps.get_model("storage", "S3ResourceLocation")

    content_type = ContentType.objects.filter(
        app_label="blam", model="collectionadditionalmetadatafile"
    ).first()

    unlinked = MetadataFile.objects.filter(collectionstructuralinfo__isnull=True)
    unlinked_ids = {str(pk): pid for pk, pid in unlinked.values_list("pk", "file_pid")}
    if not unlinked_ids:
        return

    if content_type is not None:
        current = {}
        for pk, pid in (
            MetadataFile.objects.filter(collectionstructuralinfo__isnull=False)
            .order_by("created_at")
            .values_list("pk", "file_pid")
        ):
            current[pid] = str(pk)

        locations = S3ResourceLocation.objects.filter(
            content_type=content_type, object_id__in=list(unlinked_ids)
        )
        for location in locations:
            target = current.get(unlinked_ids[location.object_id])
            if target is None or S3ResourceLocation.objects.filter(
                content_type=content_type, object_id=target
            ).exists():
                location.delete()
            else:
                location.object_id = target
                location.save(update_fields=["object_id"])

    MetadataFile.objects.filter(pk__in=list(unlinked_ids)).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("blam", "0021_index_resource_file_pid"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("storage", "0019_media_status_from_file_checks"),
    ]

    operations = [
        migrations.RunPython(delete_unlinked_rows, migrations.RunPython.noop),
    ]
