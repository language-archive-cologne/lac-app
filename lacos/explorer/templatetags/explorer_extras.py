import ast
import re
from urllib.parse import quote

from django import template
from django.template.defaultfilters import stringfilter
from django.utils.html import conditional_escape, format_html, mark_safe
from django.utils.safestring import SafeString

from lacos.explorer.identifier_display import (
    format_identifier_html,
    format_identifier_icon_html,
)
from lacos.explorer.match_reasons import bundle_match_reasons_csv
from lacos.explorer.media_utils import (
    determine_media_type,
    is_annotation_file as media_utils_is_annotation_file,
    is_media_type as media_utils_is_media_type,
)
from lacos.explorer.search_navigation import validated_search_back_url

register = template.Library()

@register.simple_tag(takes_context=True)
def back_query(context):
    """Return ``?back=<current-search-url>`` for detail-page links."""
    request = context.get("request")
    if request is None:
        return ""
    return "?back=" + quote(request.get_full_path(), safe="")


@register.simple_tag(takes_context=True)
def safe_back_url(context):
    """Return the validated ``?back=`` search URL, or '' if missing/unsafe."""
    request = context.get("request")
    if request is None:
        return ""
    return validated_search_back_url(request, request.GET.get("back"))

FACET_PARAM_NAMES = {
    "keyword", "language", "year", "country", "region", "provider", "access", "license",
    "topic", "collection", "file_type",
}


@register.simple_tag(takes_context=True)
def facet_toggle_url(context, facet_name, value):
    """Toggle a facet value on/off in the current URL. Resets page param."""
    request = context["request"]
    params = request.GET.copy()

    current = params.getlist(facet_name)
    if value in current:
        current.remove(value)
    else:
        current.append(value)

    params.setlist(facet_name, current)
    params.pop("page", None)

    return f"?{params.urlencode()}" if params else "?"


@register.simple_tag(takes_context=True)
def facet_remove_url(context, facet_name, value):
    """Remove a specific facet value from the current URL. Resets page param."""
    request = context["request"]
    params = request.GET.copy()

    current = params.getlist(facet_name)
    if value in current:
        current.remove(value)
    params.setlist(facet_name, current)
    params.pop("page", None)

    return f"?{params.urlencode()}" if params else "?"


@register.simple_tag(takes_context=True)
def clear_all_filters_url(context):
    """Remove all facet params, field_* params, and q; keep sort/order only."""
    request = context["request"]
    params = request.GET.copy()

    for key in list(params.keys()):
        if key in FACET_PARAM_NAMES or key in ("q", "page", "search_in") or key.startswith("row_"):
            del params[key]

    return f"?{params.urlencode()}" if params else "?"


@register.simple_tag(takes_context=True)
def facet_sort_url(context, sort_field):
    """Build sort URL preserving all facet/search params. Toggles order."""
    request = context["request"]
    params = request.GET.copy()

    current_sort = params.get("sort", "name")
    current_order = params.get("order", "asc")

    if current_sort == sort_field:
        new_order = "desc" if current_order == "asc" else "asc"
    else:
        new_order = "asc"

    params["sort"] = sort_field
    params["order"] = new_order
    params.pop("page", None)

    return f"?{params.urlencode()}"

@register.filter
@stringfilter
def strip_hdl(value):
    """Strip the hdl: prefix from a handle/identifier string for use in URLs."""
    if value.startswith('hdl:'):
        return value[4:]
    return value


@register.filter
@stringfilter
def handle_resolver_url(value):
    """Return an actionable Handle resolver URL for hdl: identifiers."""
    value = value.strip()
    if value.startswith("hdl:"):
        return f"https://hdl.handle.net/{value[4:]}"
    return value


@register.simple_tag
def segment_fragment(annotation):
    """Return the Media Fragments anchor citing one ELAN annotation.

    Only the time range is cited: ELAN renumbers ANNOTATION_IDs on some
    exports, so an id would not survive. Appended to a resource's handle URL
    this yields a citable segment link (issue #1):

        https://hdl.handle.net/11341/<pid>#t=20.500,24.000

    Returns "" for an annotation with no start offset, which cannot be cited.
    """
    start = annotation.get("start")
    if start is None:
        return ""

    fragment = f"#t={start:.3f}"

    end = annotation.get("end")
    if end is not None:
        fragment += f",{end:.3f}"

    return fragment


@register.filter
@stringfilter
def urlize_text(text):
    """
    Convert plain text URLs and DOIs in the text to clickable links.
    """
    if not text:
        return ""
    
    # If text is already marked safe, don't process it again
    if isinstance(text, SafeString):
        return text
    
    # Define patterns
    doi_pattern = r'https?://doi.org/10\.\d{4,}/[a-zA-Z0-9./-]+|doi:10\.\d{4,}/[a-zA-Z0-9./-]+|10\.\d{4,}/[a-zA-Z0-9./-]+'
    url_pattern = r'https?://[^\s<>"]+|www\.[^\s<>"]+'
    
    # Combined pattern to find all URLs and DOIs
    pattern = f'({doi_pattern}|{url_pattern})'
    
    rendered = []
    last_end = 0

    for match in re.finditer(pattern, text, flags=re.IGNORECASE):
        rendered.append(str(conditional_escape(text[last_end:match.start()])))

        url = match.group(0)
        if url.startswith('10.'):
            full_url = f'https://doi.org/{url}'
        elif url.startswith('doi:'):
            full_url = f'https://doi.org/{url[4:]}'
        elif url.startswith('www.'):
            full_url = f'https://{url}'
        else:
            full_url = url

        rendered.append(str(format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer" class="text-blue-600 hover:underline">{}</a>',
            full_url,
            url,
        )))
        last_end = match.end()

    rendered.append(str(conditional_escape(text[last_end:])))
    return mark_safe("".join(rendered))


@register.filter
def media_type(resource):
    """
    Return a normalized media type string for the supplied resource.
    """
    if not resource:
        return ""

    detected = determine_media_type(
        getattr(resource, "mime_type", None),
        getattr(resource, "file_name", None),
    )
    return detected or ""


@register.filter
def urlize_paragraphs(text):
    """Render plain text as one paragraph per source line, with URLs and DOIs linked."""
    if not text:
        return ""

    lines = (line.strip() for line in str(text).splitlines())
    return mark_safe(
        "".join(f"<p>{urlize_text(line)}</p>" for line in lines if line)
    )


@register.simple_tag
def citation_html(citation, title="", url=""):
    """Render a plain citation with the title as <cite> and the URL as a link.

    The citation text does not change, so the copy button can use the plain
    string. A title or URL that is not found in the citation is ignored.
    """
    if not citation:
        return ""

    html = str(conditional_escape(citation))

    escaped_title = str(conditional_escape(title or ""))
    if escaped_title:
        html = html.replace(
            f". {escaped_title}.",
            f'. <cite class="italic">{escaped_title}</cite>.',
            1,
        )

    escaped_url = str(conditional_escape(url or ""))
    if escaped_url and escaped_url in html:
        link = (
            f'<a href="{escaped_url}" class="text-primary hover:underline">'
            f"{escaped_url}</a>"
        )
        head, _, tail = html.rpartition(escaped_url)
        html = f"{head}{link}{tail}"

    return mark_safe(html)


@register.filter
def people_byline(people):
    """Prepare people for a compact byline with numbered affiliations.

    The order of the people does not change. Each distinct affiliation gets
    a number in order of first use, as in the author line of a paper. The
    numbers are left out when all people share one affiliation.
    """
    affiliations: list[str] = []
    entries = []
    for person in people or []:
        affiliation = (getattr(person, "affiliation", None) or "").strip()
        if affiliation and affiliation not in affiliations:
            affiliations.append(affiliation)
        name = " ".join(
            part.strip()
            for part in (
                getattr(person, "given_name", None),
                getattr(person, "family_name", None),
            )
            if part and part.strip()
        )
        entries.append(
            {
                "name": name,
                "affiliation": affiliation,
                "role": normalize_role(getattr(person, "role", None)),
                "identifier": mark_safe(
                    format_identifier_icon_html(
                        getattr(person, "name_identifier", None),
                        getattr(person, "name_identifier_type", None),
                    )
                ),
            }
        )

    numbered = len(affiliations) > 1 or any(
        not entry["affiliation"] for entry in entries
    )
    for entry in entries:
        entry["marker"] = (
            affiliations.index(entry["affiliation"]) + 1
            if numbered and entry["affiliation"]
            else None
        )

    return {"people": entries, "affiliations": affiliations, "numbered": numbered}


@register.filter
def creator_identifier_display(creator):
    """Return formatted HTML for a creator's name identifier."""
    return mark_safe(
        format_identifier_html(
            getattr(creator, "name_identifier", None),
            getattr(creator, "name_identifier_type", None),
        )
    )


@register.filter
def is_media_type(resource, target_type: str) -> bool:
    """
    Convenience filter to check whether a resource matches a specific media type.
    """
    if not resource or not target_type:
        return False

    return media_utils_is_media_type(
        getattr(resource, "mime_type", None),
        getattr(resource, "file_name", None),
        target_type,
    )


@register.filter
def is_annotation(resource) -> bool:
    """Return True when the resource is an ELAN annotation file (.eaf/.elan)."""
    if not resource:
        return False
    return media_utils_is_annotation_file(
        getattr(resource, "mime_type", None),
        getattr(resource, "file_name", None),
    )


@register.filter
def file_extension(resource):
    """Return the uppercased file extension from a resource's file_name (e.g. 'WAV')."""
    file_name = getattr(resource, "file_name", None) or ""
    if "." in file_name:
        return file_name.rsplit(".", 1)[-1].upper()
    return ""


@register.filter
@stringfilter
def render_search_snippet(text):
    """Render search snippets while allowing only <mark> tags."""
    if not text:
        return ""

    escaped = conditional_escape(text)
    rendered = escaped.replace("&lt;mark&gt;", "<mark>").replace("&lt;/mark&gt;", "</mark>")
    return mark_safe(rendered)


@register.filter
def split_csv(value):
    """Split a comma-separated string into trimmed values."""
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


@register.filter
def normalize_role(value):
    """Normalize role values that may be stored as list-like strings."""
    if not value:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item).strip() for item in value if str(item).strip())

    text = str(value).strip()
    if not text:
        return ""

    try:
        parsed = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return text

    if isinstance(parsed, (list, tuple)):
        return ", ".join(str(item).strip() for item in parsed if str(item).strip())
    return str(parsed).strip()


@register.filter
def highlight_query(text, query):
    """Highlight literal query matches in plain text, escaping other HTML.

    Supports multiple terms separated by ``|`` so field-search views can
    highlight each per-field value independently.
    """
    text = text or ""
    query = (query or "").strip()
    escaped = conditional_escape(text)
    if not query:
        return mark_safe(escaped)

    terms = [t.strip() for t in query.split("|") if t.strip()]
    if not terms:
        return mark_safe(escaped)

    pattern = re.compile("|".join(re.escape(t) for t in terms), flags=re.IGNORECASE)
    rendered = pattern.sub(lambda match: f"<mark>{match.group(0)}</mark>", str(escaped))
    return mark_safe(rendered)


def _tokenize_query(query: str) -> list[str]:
    tokens: list[str] = []
    for part in query.split("|"):
        tokens.extend(t.lower() for t in part.split() if t.strip())
    return tokens


def _text_matches_query(text: str, tokens: list[str]) -> bool:
    if not text or not tokens:
        return False
    lowered = text.lower()
    words = re.findall(r"\w+", lowered)
    return any(token in lowered or any(word.startswith(token) for word in words) for token in tokens)


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


@register.filter
def collection_match_reasons(collection, query):
    """Infer matched collection fields for advanced search display."""
    tokens = _tokenize_query((query or "").strip())
    if not tokens:
        return ""

    reasons: list[str] = []
    if _text_matches_query(getattr(collection, "identifier", ""), tokens):
        reasons.append("identifier")

    gi = getattr(collection, "get_general_info", None)
    if gi:
        if _text_matches_query(getattr(gi, "display_title", ""), tokens):
            reasons.append("title")
        if _text_matches_query(getattr(gi, "description", ""), tokens):
            reasons.append("description")
        keywords = getattr(gi, "keywords", None)
        if keywords and any(
            _text_matches_query(getattr(kw, "value", ""), tokens) for kw in keywords.all()
        ):
            reasons.append("keyword")
        location = getattr(gi, "location", None)
        if location:
            if _text_matches_query(getattr(location, "location_name", ""), tokens):
                reasons.append("location")
            if (
                _text_matches_query(getattr(location, "country_name", ""), tokens)
                or _text_matches_query(getattr(location, "country_facet", ""), tokens)
            ):
                reasons.append("country")
        object_languages = getattr(gi, "object_languages", None)
        if object_languages and any(
            _text_matches_query(getattr(lang, "name", ""), tokens)
            or _text_matches_query(getattr(lang, "display_name", ""), tokens)
            for lang in object_languages.all()
        ):
            reasons.append("language")

    pub = getattr(collection, "get_publication_info", None)
    if pub:
        if _text_matches_query(getattr(pub, "data_provider", ""), tokens):
            reasons.append("data provider")
        if any(
            _text_matches_query(getattr(creator, "family_name", ""), tokens)
            or _text_matches_query(getattr(creator, "given_name", ""), tokens)
            for creator in pub.creators.all()
        ):
            reasons.append("creator")
        if any(
            _text_matches_query(getattr(contributor, "family_name", ""), tokens)
            or _text_matches_query(getattr(contributor, "given_name", ""), tokens)
            or _text_matches_query(getattr(contributor, "contributor_display_name", ""), tokens)
            or _text_matches_query(getattr(contributor, "role", ""), tokens)
            for contributor in pub.contributors.all()
        ):
            reasons.append("contributor")

    return ", ".join(_dedupe(reasons))


@register.filter
def bundle_match_reasons(bundle, query):
    """Infer matched bundle fields for advanced search display."""
    return bundle_match_reasons_csv(bundle, query)
