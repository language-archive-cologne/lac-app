import uuid
from urllib.parse import unquote

from django.db import models
from django.http import Http404


def resolve_identifier(
    model_or_queryset: type[models.Model] | models.QuerySet,
    identifier: str,
) -> models.Model:
    """Resolve an identifier as UUID or handle.

    Tries UUID first, then handle (identifier field), with URL decoding.
    Accepts a model class or a queryset (e.g. one with prefetches applied).
    Raises Http404 if not found.
    """
    if isinstance(model_or_queryset, models.QuerySet):
        queryset = model_or_queryset
    else:
        queryset = model_or_queryset.objects.all()
    model = queryset.model

    try:
        uid = uuid.UUID(identifier)
        return queryset.get(pk=uid)
    except (ValueError, model.DoesNotExist):
        pass

    decoded = unquote(identifier)
    try:
        return queryset.get(identifier=decoded)
    except model.DoesNotExist:
        pass

    raise Http404(f"{model.__name__} not found: {identifier}")
