"""Presentations: service rules, API permissions, rendering.

The two-user tests are the point: a deck that is not yours must answer 404,
never 403, and must never be readable or downloadable by another reader.
"""
import pytest
from pptx import Presentation as PptxPresentation

from apps.presentations import services
from apps.presentations.models import Presentation, PresentationVersion
from apps.presentations.rendering import render_pptx
from apps.presentations.services import PresentationError

pytestmark = pytest.mark.django_db

SPEC = {
    "title": "Les volcans",
    "theme": {"bg": "0F2B46", "accent": "E4572E"},
    "slides": [
        {"layout": "title", "title": "Les volcans", "subtitle": "Un voyage au cœur de la Terre"},
        {"layout": "bullets", "title": "Types de volcans", "bullets": ["Bouclier", "Stratovolcan"]},
        {"layout": "section", "title": "Partie 2"},
    ],
}


def make_deck(user, title="Les volcans"):
    return services.create_presentation(user, title=title, spec=SPEC)


class TestRendering:
    def test_renders_a_valid_pptx(self):
        data = render_pptx(SPEC)
        assert data[:2] == b"PK"  # zip signature
        import io

        prs = PptxPresentation(io.BytesIO(data))
        assert len(prs.slides) == 3

    def test_unknown_layout_falls_back_to_bullets(self):
        data = render_pptx({"slides": [{"layout": "nonsense", "title": "T", "bullets": ["a"]}]})
        assert data[:2] == b"PK"

    def test_empty_spec_still_renders_one_title_slide(self):
        import io

        prs = PptxPresentation(io.BytesIO(render_pptx({})))
        assert len(prs.slides) == 1


class TestRules:
    def test_create_makes_version_1_with_a_file(self, bob):
        deck = make_deck(bob)
        assert deck.owner == bob
        version = services.current_version(deck)
        assert version.number == 1
        assert version.document is not None
        assert version.document.filename.endswith(".pptx")

    def test_update_creates_a_new_version(self, bob):
        deck = make_deck(bob)
        services.update_presentation(bob, deck.pk, {"title": "V2", "slides": [{"layout": "section", "title": "S"}]})
        assert deck.versions.count() == 2
        assert services.current_version(deck).number == 2

    def test_restore_re_renders_the_old_spec(self, bob):
        deck = make_deck(bob)
        services.update_presentation(bob, deck.pk, {"title": "V2", "slides": []})
        restored = services.restore_version(bob, deck.pk, 1)
        assert restored.number == 3
        assert restored.spec["slides"][0]["layout"] == "title"

    def test_reader_cannot_see_another_users_deck(self, make_user):
        owner = make_user("owner", role="reader")
        other = make_user("other", role="reader")
        deck = make_deck(owner)
        with pytest.raises(PresentationError) as exc:
            services.get_presentation(other, deck.pk)
        assert exc.value.code == "presentation_not_found"

    def test_admin_reads_all_but_cannot_write_others(self, make_user, library_admin):
        owner = make_user("owner2", role="reader")
        deck = make_deck(owner)
        assert services.get_presentation(library_admin, deck.pk).pk == deck.pk
        with pytest.raises(PresentationError) as exc:
            services.update_presentation(library_admin, deck.pk, {"slides": []})
        assert exc.value.code == "presentation_not_found"

    def test_foreign_image_document_is_refused(self, make_user):
        owner = make_user("img_owner", role="reader")
        other = make_user("img_other", role="reader")
        from apps.documents.models import Document

        foreign = Document.objects.create(
            owner=other,
            title="secret.png",
            filename="secret.png",
            content_type="image/png",
            size=1,
            sha256="x" * 64,
            storage_key="sha256/xx/secret.png",
        )
        spec = {"slides": [{"layout": "image", "title": "T", "image_document_id": str(foreign.pk)}]}
        with pytest.raises(PresentationError) as exc:
            services.create_presentation(owner, title="T", spec=spec)
        assert exc.value.code == "document_not_found"

    def test_too_many_slides_is_refused(self, bob):
        spec = {"slides": [{"layout": "section", "title": f"S{i}"} for i in range(61)]}
        with pytest.raises(PresentationError) as exc:
            services.create_presentation(bob, title="T", spec=spec)
        assert exc.value.code == "too_many_slides"

    def test_delete_removes_the_deck(self, bob):
        deck = make_deck(bob)
        services.delete_presentation(bob, deck.pk)
        assert not Presentation.objects.filter(pk=deck.pk).exists()

    def test_download_returns_pptx_bytes(self, bob):
        deck = make_deck(bob)
        filename, data = services.pptx_bytes_for(bob, deck.pk)
        assert filename.endswith(".pptx")
        assert data[:2] == b"PK"


class TestApi:
    def test_create_and_download(self, client_for, bob):
        client = client_for(bob)
        response = client.post("/api/v1/presentations", {"title": "Les volcans", "spec": SPEC}, format="json")
        assert response.status_code == 201
        deck_id = response.data["id"]
        assert response.data["slide_count"] == 3

        download = client.get(f"/api/v1/presentations/{deck_id}/download")
        assert download.status_code == 200
        assert b"PK" in download.content[:2]

    def test_other_user_gets_404_everywhere(self, client_for, make_user):
        owner = make_user("api_owner", role="reader")
        other = make_user("api_other", role="reader")
        deck = make_deck(owner)
        client = client_for(other)
        assert client.get(f"/api/v1/presentations/{deck.pk}").status_code == 404
        assert client.get(f"/api/v1/presentations/{deck.pk}/download").status_code == 404
        assert client.patch(f"/api/v1/presentations/{deck.pk}", {"spec": {}}, format="json").status_code == 404
        assert client.delete(f"/api/v1/presentations/{deck.pk}").status_code == 404

    def test_list_is_per_user(self, client_for, make_user):
        alice = make_user("alice", role="reader")
        bruno = make_user("bruno", role="reader")
        make_deck(alice, "Deck Alice")
        make_deck(bruno, "Deck Bruno")
        response = client_for(alice).get("/api/v1/presentations")
        titles = [item["title"] for item in response.data["results"]]
        assert titles == ["Deck Alice"]

    def test_update_creates_version_via_api(self, client_for, bob):
        client = client_for(bob)
        deck = make_deck(bob)
        response = client.patch(
            f"/api/v1/presentations/{deck.pk}",
            {"spec": {"title": "V2", "slides": [{"layout": "section", "title": "S"}]}},
            format="json",
        )
        assert response.status_code == 200
        assert PresentationVersion.objects.filter(presentation=deck).count() == 2
