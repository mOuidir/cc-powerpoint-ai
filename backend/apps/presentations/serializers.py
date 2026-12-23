from rest_framework import serializers

from apps.documents.serializers import DocumentSummarySerializer
from apps.presentations import services
from apps.presentations.models import Presentation, PresentationVersion


class PresentationVersionSerializer(serializers.ModelSerializer):
    document = DocumentSummarySerializer(read_only=True)

    class Meta:
        model = PresentationVersion
        fields = ("id", "number", "spec", "document", "source", "created_at")
        read_only_fields = fields


class PresentationSerializer(serializers.ModelSerializer):
    """A deck as the front sees it.

    Reading: `current_version` + `slide_count` are annotations from the service
    layer. Writing: `spec` is the JSON deck description (see `rendering.py`);
    every write creates a new version, never edits history in place.
    """

    slide_count = serializers.SerializerMethodField()
    current_version = serializers.SerializerMethodField()
    owner_name = serializers.CharField(source="owner.username", read_only=True)

    class Meta:
        model = Presentation
        fields = ("id", "title", "brief", "owner", "owner_name", "slide_count", "current_version", "created_at", "updated_at")
        read_only_fields = ("id", "owner", "owner_name", "created_at", "updated_at")

    def get_slide_count(self, obj) -> int:
        version = services.current_version(obj)
        return len((version.spec or {}).get("slides") or []) if version else 0

    def get_current_version(self, obj):
        version = services.current_version(obj)
        return version.number if version else None


class PresentationWriteSerializer(serializers.Serializer):
    """Input for create/update: a title/brief plus the full deck spec."""

    title = serializers.CharField(max_length=255, required=False, allow_blank=True)
    brief = serializers.CharField(max_length=500, required=False, allow_blank=True)
    spec = serializers.JSONField(required=False)
