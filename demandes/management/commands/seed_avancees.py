from django.core.management.base import BaseCommand
from demandes.models import Avancee, EtapeAvancee

DONNEES = [
    dict(
        slug="legitimite", nom_menu="Légitimité des quantités", icone="Scale", ordre=1,
        titre="Évaluer la légitimité de la quantité demandée",
        objectif="Vérifier automatiquement que chaque quantité demandée reste raisonnable "
                 "par rapport aux plafonds officiels du ministère.",
        description="Calcul algorithmique comparant la demande aux plafonds officiels du ministère.",
        composant="LEGITIMITE", statut="ACTIVE",
        etapes=[
            "Chaque produit demandé est comparé à son plafond officiel.",
            "Sous le plafond, la ligne obtient 100 %. Au-dessus, le score baisse avec le dépassement.",
            "À partir du double du plafond, le score tombe à 0 %.",
            "Le score de la demande est la moyenne des scores de ses lignes.",
        ],
    ),
    dict(
        slug="regroupement-zone", nom_menu="Regroupement géographique", icone="MapPinned", ordre=2,
        titre="Regrouper les demandes similaires ou géographiquement proches",
        objectif="Consolider les commandes d'une même zone pour organiser une seule tournée "
                 "de livraison au lieu de plusieurs livraisons isolées.",
        description="Algorithme DBSCAN (distance de Haversine) qui réunit les commerces voisins "
                    "et additionne leurs quantités par produit.",
        composant="REGROUPEMENT", statut="ACTIVE",
        etapes=[
            "Seules les demandes en attente dont le commerce est localisé sont prises en compte.",
            "DBSCAN réunit les commerces situés à moins du rayon choisi les uns des autres.",
            "Un groupe doit compter au moins le nombre minimal de commerces ; sinon le commerce reste isolé.",
            "Pour chaque groupe, les quantités sont additionnées par produit.",
            "Les groupes sont classés par nombre de demandes : le premier est livré en priorité.",
        ],
    ),
]


class Command(BaseCommand):
    help = "Crée ou met à jour les avancées du projet."

    def handle(self, *args, **options):
        for d in DONNEES:
            etapes = d.pop("etapes")
            a, _ = Avancee.objects.update_or_create(slug=d["slug"], defaults=d)
            a.etapes.all().delete()
            EtapeAvancee.objects.bulk_create(
                EtapeAvancee(avancee=a, ordre=i, texte=t) for i, t in enumerate(etapes, 1)
            )
        self.stdout.write(self.style.SUCCESS("Avancées enregistrées."))