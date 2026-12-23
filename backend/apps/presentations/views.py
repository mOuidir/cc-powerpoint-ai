from django.http import HttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.presentations import services
from apps.presentations.serializers import (
    PresentationSerializer,
    PresentationVersionSerializer,
    PresentationWriteSerializer,
)
from apps.presentations.services import PresentationError

# Business rule -> HTTP status. "Not yours" is 404, never 403 (id existence).
ERROR_STATUS = {
    "presentation_not_found": status.HTTP_404_NOT_FOUND,
    "version_not_found": status.HTTP_404_NOT_FOUND,
    "document_not_found": status.HTTP_404_NOT_FOUND,
    "invalid_spec": status.HTTP_400_BAD_REQUEST,
    "invalid_layout": status.HTTP_400_BAD_REQUEST,
    "too_many_slides": status.HTTP_400_BAD_REQUEST,
    "title_required": status.HTTP_400_BAD_REQUEST,
}


def presentation_error_response(exc: PresentationError) -> Response:
    return Response(
        {"error": exc.message, "code": exc.code},
        status=ERROR_STATUS.get(exc.code, status.HTTP_400_BAD_REQUEST),
    )


class PresentationViewSet(viewsets.ModelViewSet):
    """Slide decks.

    GET    /presentations?q=          (own decks; admins read all)
    POST   /presentations             {title, brief, spec} -> version 1
    GET    /presentations/<id>        (detail + current version)
    PATCH  /presentations/<id>        {spec} -> new version
    DELETE /presentations/<id>        (owner only)
    POST   /presentations/<id>/restore {version: N}
    GET    /presentations/<id>/download -> the rendered .pptx file
    GET    /presentations/<id>/versions -> version history

    Writes go through `services` (the same rules the agent tools will call).
    """

    serializer_class = PresentationSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]

    def get_queryset(self):
        return services.search_presentations(self.request.user, self.request.query_params.get("q", ""))

    def create(self, request, *args, **kwargs):
        serializer = PresentationWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        spec = data.get("spec") or {}
        try:
            presentation = services.create_presentation(
                request.user,
                title=data.get("title") or spec.get("title") or "",
                brief=data.get("brief", ""),
                spec=spec,
            )
        except PresentationError as exc:
            return presentation_error_response(exc)
        response = Response(PresentationSerializer(presentation).data, status=status.HTTP_201_CREATED)
        return response

    def update(self, request, *args, **kwargs):
        serializer = PresentationWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        spec = serializer.validated_data.get("spec")
        if spec is None:
            return Response(
                {"error": "A spec is required to create a new version.", "code": "invalid_spec"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            services.update_presentation(request.user, self.kwargs["pk"], spec)
        except PresentationError as exc:
            return presentation_error_response(exc)
        presentation = services.get_presentation(request.user, self.kwargs["pk"])
        return Response(PresentationSerializer(presentation).data)

    def destroy(self, request, *args, **kwargs):
        try:
            services.delete_presentation(request.user, self.kwargs["pk"])
        except PresentationError as exc:
            return presentation_error_response(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        serializer = PresentationWriteSerializer(data=request.data)
        # version number rides along in the same payload namespace
        try:
            number = int(request.data.get("version"))
        except (TypeError, ValueError):
            return Response(
                {"error": "A version number is required.", "code": "invalid_spec"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer.is_valid(raise_exception=False)
        try:
            services.restore_version(request.user, pk, number)
        except PresentationError as exc:
            return presentation_error_response(exc)
        presentation = services.get_presentation(request.user, pk)
        return Response(PresentationSerializer(presentation).data)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        try:
            presentation = services.get_presentation(request.user, pk)
        except PresentationError as exc:
            return presentation_error_response(exc)
        versions = presentation.versions.order_by("-number")
        return Response(PresentationVersionSerializer(versions, many=True).data)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        try:
            filename, data = services.pptx_bytes_for(request.user, pk)
        except PresentationError as exc:
            return presentation_error_response(exc)
        response = HttpResponse(
            data,
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
