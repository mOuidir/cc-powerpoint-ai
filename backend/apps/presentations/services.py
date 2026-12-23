"""Presentation business rules, in ONE place.

The REST views call these functions, and so will the agent tools (MCP, later
exercise). A rule such as "a deck that is not yours does not exist for you"
lives here once, so a human click and an agent action can never disagree.

Rules never trust the caller: `user` is an EXPLICIT parameter of every
function. It comes from the authenticated request (or from the identity
Django stamped on the agent run), never from an argument a model could
choose. A document id received from a client (uploaded image to insert) is
never used directly: it goes through `documents.provisional.attachable_document`.

Who can do what (decision of THIS app, change it here and nowhere else):
- EVERYONE creates and manages their OWN presentations.
- A presentation that is not yours answers "not found" (404 semantics),
  EXCEPT library admins may READ every presentation (to help a student) but
  still cannot change someone else's: `visible_*` reads, `managed_*` writes.
- Every write creates a new `PresentationVersion` (spec snapshot + rendered
  .pptx); previous versions stay restorable.
"""
from __future__ import annotations

import copy
import hashlib
import io

from django.db import transaction
from django.db.models import Max, Q, QuerySet

from apps.documents import provisional, storage
from apps.documents.models import Document
from apps.presentations import rendering
from apps.presentations.models import Presentation, PresentationVersion
from apps.users.roles import is_library_admin

MAX_SLIDES = 60
PPTX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


class PresentationError(Exception):
    """A business rule refused the action. `code` is stable, `message` is for humans."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


# --- Visibility: one permission decision per concern ----------------------------


def visible_presentations(user) -> QuerySet[Presentation]:
    """Presentations `user` may READ: their own, or all for a library admin."""
    return Presentation.objects.all() if is_library_admin(user) else Presentation.objects.filter(owner=user)


def managed_presentations(user) -> QuerySet[Presentation]:
    """Presentations `user` may CHANGE: their own, always."""
    return Presentation.objects.filter(owner=user)


def search_presentations(user, query: str = "") -> QuerySet[Presentation]:
    decks = visible_presentations(user)
    if query.strip():
        decks = decks.filter(Q(title__icontains=query.strip()) | Q(brief__icontains=query.strip()))
    return decks


def _managed_or_404(user, presentation_id) -> Presentation:
    presentation = managed_presentations(user).filter(pk=presentation_id).first()
    if presentation is None:
        raise PresentationError("presentation_not_found", "This presentation does not exist.")
    return presentation


def _visible_or_404(user, presentation_id) -> Presentation:
    presentation = visible_presentations(user).filter(pk=presentation_id).first()
    if presentation is None:
        raise PresentationError("presentation_not_found", "This presentation does not exist.")
    return presentation


# --- Spec handling ---------------------------------------------------------------


def _normalize_spec(user, spec: dict) -> dict:
    """Validate a client spec and resolve its image references.

    Every `image_document_id` must be one of the user's OWN uploads
    (`attachable_document`): a raw id from a client/agent is never trusted.
    Confirmed in the caller's transaction by `_confirm_images`.
    """
    if not isinstance(spec, dict):
        raise PresentationError("invalid_spec", "The presentation spec must be a JSON object.")
    slides = spec.get("slides")
    if slides is not None and not isinstance(slides, list):
        raise PresentationError("invalid_spec", "Slides must be a list.")
    if slides is not None and len(slides) > MAX_SLIDES:
        raise PresentationError("too_many_slides", f"A presentation cannot have more than {MAX_SLIDES} slides.")
    normalized = copy.deepcopy(spec)
    normalized.setdefault("slides", [])
    for slide in normalized["slides"]:
        if not isinstance(slide, dict):
            raise PresentationError("invalid_spec", "Each slide must be a JSON object.")
        if slide.get("layout") is not None and slide["layout"] not in rendering.LAYOUTS:
            raise PresentationError("invalid_layout", f"Unknown slide layout: {slide['layout']!r}.")
        document_id = slide.get("image_document_id")
        if document_id:
            document = provisional.attachable_document(user, document_id)
            if document is None:
                raise PresentationError("document_not_found", "This document does not exist.")
            slide["image_document_id"] = str(document.pk)
    return normalized


def _confirm_images(user, spec: dict) -> None:
    """Made permanent every image the spec references. Call inside the transaction."""
    for slide in spec.get("slides", []):
        document_id = slide.get("image_document_id")
        if document_id:
            document = provisional.attachable_document(user, document_id)
            if document is not None:
                provisional.confirm(document)


def _store_pptx(user, presentation: Presentation, pptx_bytes: bytes) -> Document:
    """Store the rendered file as a Document owned by `user` (content-addressed)."""
    stored = storage.save(io.BytesIO(pptx_bytes), extension="pptx")
    return Document.objects.create(
        owner=user,
        title=f"{presentation.title}.pptx",
        filename=f"{presentation.title}.pptx",
        content_type=PPTX_CONTENT_TYPE,
        size=stored.size,
        sha256=stored.sha256,
        storage_key=stored.key,
        status=Document.Status.READY,
    )


def _next_number(presentation: Presentation) -> int:
    latest = presentation.versions.aggregate(value=Max("number"))["value"]
    return (latest or 0) + 1


def _create_version(user, presentation: Presentation, spec: dict, *, source: str) -> PresentationVersion:
    """Render + store + version. Must be called inside a transaction."""
    normalized = _normalize_spec(user, spec)
    _confirm_images(user, normalized)
    pptx_bytes = rendering.render_pptx(normalized)
    document = _store_pptx(user, presentation, pptx_bytes)
    return PresentationVersion.objects.create(
        presentation=presentation,
        number=_next_number(presentation),
        spec=normalized,
        document=document,
        source=source,
    )


def current_version(presentation: Presentation) -> PresentationVersion | None:
    return presentation.versions.order_by("-number").first()


def current_spec(presentation: Presentation) -> dict:
    version = current_version(presentation)
    return dict(version.spec) if version else {"title": presentation.title, "slides": []}


# --- Presentation lifecycle -------------------------------------------------------


@transaction.atomic
def create_presentation(user, *, title: str, spec: dict, brief: str = "", source: str = "page") -> Presentation:
    """Create a deck owned by `user` from a spec, rendered to .pptx (version 1)."""
    if not title or not title.strip():
        raise PresentationError("title_required", "A presentation needs a title.")
    presentation = Presentation.objects.create(owner=user, title=title.strip(), brief=brief)
    _create_version(user, presentation, spec if isinstance(spec, dict) else {}, source=source)
    return presentation


@transaction.atomic
def update_presentation(user, presentation_id, spec: dict, *, source: str = "page") -> PresentationVersion:
    """Replace the deck's spec with a new version (the edit path for page AND agent)."""
    presentation = _managed_or_404(user, presentation_id)
    presentation.title = (spec.get("title") or presentation.title).strip()[:255] or presentation.title
    presentation.save(update_fields=["title", "updated_at"])
    return _create_version(user, presentation, spec, source=source)


@transaction.atomic
def restore_version(user, presentation_id, version_number: int, *, source: str = "restore") -> PresentationVersion:
    """Re-render an old version's spec as the new current version."""
    presentation = _managed_or_404(user, presentation_id)
    old = presentation.versions.filter(number=version_number).first()
    if old is None:
        raise PresentationError("version_not_found", "This version does not exist.")
    return _create_version(user, presentation, copy.deepcopy(old.spec), source=source)


@transaction.atomic
def delete_presentation(user, presentation_id) -> None:
    """Delete a deck the user owns (admins may only read others': 404 for writes)."""
    presentation = _managed_or_404(user, presentation_id)
    documents = [v.document for v in presentation.versions.all() if v.document_id]
    presentation.delete()
    from apps.documents import lifecycle

    for document in documents:
        lifecycle.delete_if_unattached(document)


def get_presentation(user, presentation_id) -> Presentation:
    """A presentation the user may read (own, or any for a library admin)."""
    return _visible_or_404(user, presentation_id)


def pptx_bytes_for(user, presentation_id) -> tuple[str, bytes]:
    """(filename, bytes) of the current version's .pptx. Owner or admin only."""
    presentation = _visible_or_404(user, presentation_id)
    version = current_version(presentation)
    if version is None or version.document_id is None:
        raise PresentationError("presentation_not_found", "This presentation has no rendered file.")
    with storage.open_file(version.document.storage_key) as handle:
        return version.document.filename, handle.read()
