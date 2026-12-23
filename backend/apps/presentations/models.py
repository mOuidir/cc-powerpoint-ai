from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Presentation(TimeStampedModel):
    """A slide deck owned by one user. The deck's content is a JSON spec,
    versioned in `PresentationVersion`; the .pptx file is rendered from it."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="presentations")
    title = models.CharField(max_length=255)
    # The audience/theme the user asked for ("for high-schoolers", "blue theme").
    brief = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.title


class PresentationVersion(TimeStampedModel):
    """One immutable state of a deck: a spec snapshot + the rendered file.

    Every edit (from the page or from the agent) creates a new version; the
    previous ones stay restorable. `spec` is the single source of truth.
    """

    presentation = models.ForeignKey(Presentation, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    spec = models.JSONField(default=dict)
    document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="presentation_versions",
    )
    # Who/what produced this version: "page", "agent", "restore".
    source = models.CharField(max_length=20, default="page")

    class Meta:
        ordering = ["presentation", "number"]
        constraints = [
            models.UniqueConstraint(
                fields=["presentation", "number"],
                name="one_version_number_per_presentation",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.presentation.title} v{self.number}"
