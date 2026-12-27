"""Teste la connexion à Gemini : python manage.py ia_check [--modeles]

N'affiche jamais la clé API. La requête de test ne contient aucune donnée du projet.
"""
from django.core.management.base import BaseCommand, CommandError

from ia import gemini_client
from ia.gemini_client import GeminiError


class Command(BaseCommand):
    help = "Vérifie la configuration Gemini (clé, modèle, réseau) avec une requête minuscule."

    def add_arguments(self, parser):
        parser.add_argument("--modeles", action="store_true",
                            help="Liste aussi les modèles utilisables avec votre clé (pour GEMINI_MODEL).")

    def handle(self, *args, **options):
        config = gemini_client.configuration_publique()
        self.stdout.write(f"Clé API   : {'configurée' if config['configuree'] else 'ABSENTE'}")
        self.stdout.write(f"Modèle    : {config['modele']}")
        self.stdout.write(f"Délai max : {config['delai_secondes']} s")
        if not config["configuree"]:
            raise CommandError("GEMINI_API_KEY est vide : renseignez-la dans le fichier .env "
                               "à la racine du projet, puis relancez cette commande.")
        try:
            if options["modeles"]:
                modeles = gemini_client.lister_modeles()
                self.stdout.write(f"Modèles disponibles ({len(modeles)}) :")
                for nom in modeles:
                    self.stdout.write(f"  - {nom}")
            resultat = gemini_client.tester_connexion()
        except GeminiError as erreur:
            raise CommandError(f"Échec ({erreur.code}) : {erreur.message_public}")
        self.stdout.write(self.style.SUCCESS(
            f"Connexion Gemini OK (modèle {resultat['modele']}, {resultat['duree_ms']} ms)."))
