from django.contrib import admin

from .models import Presentation, PresentationVersion


@admin.register(Presentation)
class PresentationAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "brief", "updated_at")
    search_fields = ("title", "brief")


@admin.register(PresentationVersion)
class PresentationVersionAdmin(admin.ModelAdmin):
    list_display = ("presentation", "number", "source", "created_at")
    list_filter = ("source",)
