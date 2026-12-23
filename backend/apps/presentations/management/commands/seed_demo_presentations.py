"""Create one demo deck for `bob` (idempotent: safe to run many times)."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.presentations import services
from apps.presentations.models import Presentation

SPEC = {
    "title": "Les volcans — démo",
    "theme": {"bg": "0F2B46", "accent": "E4572E", "font": "Calibri"},
    "slides": [
        {"layout": "title", "title": "Les volcans", "subtitle": "Une présentation générée par l'agent"},
        {"layout": "section", "title": "Types de volcans"},
        {"layout": "bullets", "title": "À retenir", "bullets": ["Bouclier : lave fluide", "Stratovolcan : éruptions explosives"]},
    ],
}


class Command(BaseCommand):
    help = "Seed one demo presentation for bob."

    def handle(self, *args, **options):
        bob = get_user_model().objects.filter(username="bob").first()
        if bob is None:
            self.stdout.write("bob introuvable: lancez d'abord seed_demo_users.")
            return
        if Presentation.objects.filter(owner=bob, title="Les volcans — démo").exists():
            self.stdout.write("Démo déjà présente, rien à faire.")
            return
        services.create_presentation(bob, title="Les volcans — démo", brief="Démo générée par l'agent", spec=SPEC)
        self.stdout.write("1 présentation de démonstration créée pour bob.")
