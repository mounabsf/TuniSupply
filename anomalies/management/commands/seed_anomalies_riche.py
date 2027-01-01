"""Jeu de données de démonstration étoffé pour le module Anomalies :

    python manage.py seed_anomalies_riche [--nombre 60] [--force]

Crée des zones et commerces supplémentaires, quelques inspecteurs, puis des signalements répartis sur les
60 derniers jours avec : statuts variés et historique de traitement, commentaires, photos de preuve (images
générées), commerces récidivistes et doublons probables. Les données sont reproductibles (graine fixe).
"""
import io
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from anomalies.models import (CommentaireSignalement, HistoriqueStatut, Inspecteur, PhotoSignalement,
                              SignalementAnomalie, StatutSignalement as S, TypeAnomalie as T)
from anomalies.services import (FENETRE_JOURS, changer_statut, enregistrer_creation, rattacher_a_alerte)
from comptes.models import Role
from demandes.models import Commerce, Produit, ZoneGeographique

MARQUEUR = "Alimentation El Fath"   # si ce commerce existe, le jeu de données a déjà été créé

ZONES = [("Ariana Centre", "Ariana"), ("Ennasr", "Ariana"), ("Ben Arous Centre", "Ben Arous"),
         ("Bizerte Ville", "Bizerte"), ("Menzel Bourguiba", "Bizerte"), ("Nabeul Ville", "Nabeul"),
         ("Hammamet", "Nabeul"), ("Kairouan Ville", "Kairouan"), ("Monastir Ville", "Monastir"),
         ("Gabès Ville", "Gabès"),
         # zones de seed_anomalies, au cas où cette commande n'a pas été lancée
         ("Bab Souika", "Tunis"), ("La Marsa", "Tunis"), ("Sfax Ville", "Sfax"), ("Sousse Médina", "Sousse")]

# (commerce, zone, poids) : un poids élevé = commerce récidiviste (beaucoup de signalements)
COMMERCES = [
    ("Alimentation El Fath", "Ariana Centre", 1), ("Épicerie Ennasr 2", "Ennasr", 1),
    ("Superette Ben Arous", "Ben Arous Centre", 1), ("Hanout Zarzouna", "Bizerte Ville", 6),
    ("Épicerie du Port Bizerte", "Bizerte Ville", 2), ("Alimentation Menzel", "Menzel Bourguiba", 1),
    ("Superette Nabeul", "Nabeul Ville", 1), ("Épicerie Hammamet Sud", "Hammamet", 2),
    ("Hanout Kairouan Médina", "Kairouan Ville", 5), ("Alimentation Aghlabides", "Kairouan Ville", 1),
    ("Épicerie Monastir Centre", "Monastir Ville", 1), ("Superette Skanes", "Monastir Ville", 1),
    ("Hanout Gabès Oasis", "Gabès Ville", 3), ("Épicerie Chenini", "Gabès Ville", 1),
    ("Épicerie El Baraka", "Bab Souika", 2), ("Alimentation Ben Salah", "Bab Souika", 2),
    ("Superette La Marsa", "La Marsa", 2), ("Hanout Chaabane", "Sfax Ville", 4),
    ("Épicerie Triki", "Sfax Ville", 3), ("Alimentation Sousse", "Sousse Médina", 2),
]

INSPECTEURS = [("inspecteur_amel", "Amel", "Gharbi", "INSP-AMEL"), ("inspecteur_walid", "Walid", "Jebali", "INSP-WALID"),
               ("inspecteur_hela", "Héla", "Mansouri", "INSP-HELA"), ("inspecteur_karim", "Karim", "Bouzid", "INSP-KARIM")]

# (produit, unité, prix légal) -> sert à générer des descriptions chiffrées réalistes
PRODUITS = [("Huile végétale", "le litre", Decimal("2.500")), ("Semoule", "le kilo", Decimal("0.800")),
            ("Sucre", "le kilo", Decimal("1.200")), ("Farine", "le kilo", Decimal("0.700")),
            ("Lait demi-écrémé", "le litre", Decimal("1.400"))]

AUTRES = ["Refus de vendre aux clients non habituels.", "Vente liée : produit subventionné contre achat d'autres articles.",
          "Aucun affichage des prix à l'entrée du commerce.", "Balance faussée : le poids affiché est inférieur au poids réel.",
          "Ticket de caisse jamais remis aux clients.", "Produits subventionnés cachés sous le comptoir.",
          "Quantité limitée par client non respectée, un même client sert plusieurs fois.",
          "Revente de produits subventionnés à un autre commerçant."]

COMMENTAIRES = ["Contrôle effectué sur place, le gérant a été averti.", "Photos prises sur place, voir pièces jointes.",
                "À revérifier la semaine prochaine.", "Le commerçant conteste le constat.",
                "Prix corrigé après notre passage.", "Un client confirme avoir payé ce prix hier.",
                "Dossier transmis au service juridique.", "Rien d'anormal constaté lors de la seconde visite.",
                "Même pratique constatée dans un commerce voisin.", "Procès-verbal dressé."]

NOTES_EN_COURS = ["Inspection prévue cette semaine.", "Commerçant convoqué.", "Contre-visite programmée.", ""]
NOTES_RESOLU = ["Prix remis en conformité.", "Stock régularisé après la visite.", "Produits périmés retirés de la vente.",
                "Amende réglée.", ""]
NOTES_REJETE = ["Constat non confirmé sur place.", "Signalement hors périmètre de contrôle.", "Informations insuffisantes."]

COULEURS = {T.PRIX_ABUSIF: (210, 100, 47), T.STOCKAGE_EXCESSIF: (95, 106, 38),
            T.PRODUIT_PERIME: (196, 68, 43), T.AUTRE: (99, 53, 32)}


CONTEXTES = ["Constaté à l'ouverture du magasin.", "Relevé lors d'une visite en fin de matinée.",
             "Plusieurs clients se sont plaints cette semaine.", "Le gérant n'a pas pu présenter de facture.",
             "Vérifié avec la liste des prix affichée au ministère.", "Constat fait en présence d'un témoin.",
             "Le commerçant dit ne pas être au courant.", "Situation observée depuis plusieurs jours.",
             "Signalé par une association de consommateurs.", "Le gérant a refusé de signer le constat."]


def description(rng, type_anomalie):
    """Texte varié (gabarit + détail de contexte) pour que deux signalements indépendants ne se ressemblent pas."""
    if type_anomalie == T.PRIX_ABUSIF:
        nom, unite, legal = rng.choice(PRODUITS)
        prix = (legal * Decimal(str(round(rng.uniform(1.3, 2.3), 2)))).quantize(Decimal("0.001"))
        p, l = str(prix).replace(".", ","), str(legal).replace(".", ",")
        base = rng.choice([f"{nom} vendu {p} DT {unite} au lieu de {l} DT (prix légal).",
                           f"Prix excessif sur {nom.lower()} : {p} DT {unite}, le tarif réglementé est de {l} DT.",
                           f"Le client a payé {nom.lower()} {p} DT {unite} alors que le plafond est fixé à {l} DT."])
    elif type_anomalie == T.STOCKAGE_EXCESSIF:
        nom, unite, _ = rng.choice(PRODUITS)
        n = rng.choice([80, 120, 200, 350, 500, 800])
        base = rng.choice([f"Environ {n} unités de {nom.lower()} entassées dans l'arrière-boutique, sans mise en vente.",
                           f"Stock de {nom.lower()} ({n} unités) très supérieur aux besoins habituels du commerce.",
                           f"Réserve cachée de {nom.lower()} : près de {n} unités stockées hors rayon."])
    elif type_anomalie == T.PRODUIT_PERIME:
        nom, _, _ = rng.choice(PRODUITS)
        j = rng.choice([3, 5, 10, 15, 30])
        base = rng.choice([f"{nom} périmé depuis {j} jours, encore exposé en rayon.",
                           f"Lot de {nom.lower()} dont la date limite est dépassée de {j} jours.",
                           f"Produits {nom.lower()} périmés ({j} jours) mélangés aux produits valides."])
    else:
        base = rng.choice(AUTRES)
    return f"{base} {rng.choice(CONTEXTES)}"


def image_de_preuve(type_anomalie, numero, rng):
    """Petite image illustrative (non réelle) : fond coloré, étagères stylisées et mention « démo »."""
    base = COULEURS[type_anomalie]
    img = Image.new("RGB", (640, 420), tuple(min(255, c + 90) for c in base))
    d = ImageDraw.Draw(img)
    for y in (110, 230, 350):
        d.rectangle([30, y, 610, y + 12], fill=base)
        x = 50
        while x < 580:
            w, h = rng.randint(30, 70), rng.randint(40, 85)
            d.rectangle([x, y - h, x + w, y], fill=tuple(rng.randint(40, 220) for _ in range(3)), outline=base)
            x += w + rng.randint(6, 18)
    d.rectangle([0, 0, 640, 34], fill=base)
    d.text((12, 11), f"PHOTO DE DEMONSTRATION - signalement #{numero}", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Ajoute un jeu de données étoffé au module Anomalies (signalements, statuts, commentaires, photos)."

    def add_arguments(self, parser):
        parser.add_argument("--nombre", type=int, default=60, help="Nombre de signalements à créer (défaut : 60).")
        parser.add_argument("--force", action="store_true", help="Recrée des signalements même si déjà fait.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if Commerce.objects.filter(nom_boutique=MARQUEUR).exists() and not opts["force"]:
            self.stdout.write("Le jeu de données étoffé existe déjà (utilisez --force pour en ajouter encore).")
            return
        rng = random.Random(2026)
        User = get_user_model()
        maintenant = timezone.now()

        # ---------- comptes, zones, commerces ----------
        commercant, _ = User.objects.get_or_create(username="commercant_demo")
        admin = User.objects.filter(is_superuser=True).first()
        inspecteurs = list(Inspecteur.objects.select_related("user"))
        for username, prenom, nom, badge in INSPECTEURS:
            user, cree = User.objects.get_or_create(username=username,
                                                    defaults={"first_name": prenom, "last_name": nom})
            if cree:
                user.set_unusable_password()      # compte de démonstration : pas de connexion possible
                user.save()
            user.profil.role = Role.INSPECTEUR
            user.profil.save(update_fields=["role"])
            inspecteurs.append(Inspecteur.objects.get_or_create(
                user=user, defaults={"badge_inspecteur": badge, "zone_intervention": "Démo"})[0])
        agents = [i.user for i in inspecteurs] + ([admin] if admin else [])      # ceux qui traitent les signalements
        auteurs_commentaires = agents + [commercant]

        zones = {nom: ZoneGeographique.objects.get_or_create(nom=nom, gouvernorat=gouv)[0] for nom, gouv in ZONES}
        for nom, unite, legal in PRODUITS:
            Produit.objects.get_or_create(nom=nom, defaults={"prix_unitaire_legal": legal,
                                                             "plafond_ministere": Decimal("30")})
        commerces = {nom: Commerce.objects.get_or_create(
            nom_boutique=nom, defaults={"commercant": commercant, "zone": zones[zone]})[0]
            for nom, zone, _ in COMMERCES}
        poids = [p for _, _, p in COMMERCES]
        noms = [n for n, _, _ in COMMERCES]

        # ---------- plan des signalements : (jours écoulés, commerce, type, description) ----------
        plan = []
        for _ in range(opts["nombre"]):
            type_anomalie = rng.choices([T.PRIX_ABUSIF, T.STOCKAGE_EXCESSIF, T.PRODUIT_PERIME, T.AUTRE],
                                        weights=[40, 20, 25, 15])[0]
            plan.append([rng.uniform(0.2, 7) if rng.random() < 0.45 else rng.uniform(7, 60), commerces[rng.choices(noms, weights=poids)[0]], type_anomalie,
                         description(rng, type_anomalie)])
        # doublons probables : on recopie (avec une légère variante) quelques signalements récents, quelques jours après
        for jours, commerce, type_anomalie, texte in rng.sample([p for p in plan if p[0] > 4 and p[2] != T.AUTRE], 5):
            variante = rng.choice([" Confirmé aussi par un client.", " Signalé de nouveau lors d'une seconde visite.",
                                   " Un voisin confirme."])
            plan.append([jours - rng.uniform(1, 3), commerce, type_anomalie, texte + variante])
        plan.sort(key=lambda p: -p[0])        # du plus ancien au plus récent

        # ---------- création ----------
        nb_photos = nb_commentaires = 0
        for jours, commerce, type_anomalie, texte in plan:
            date = maintenant - timedelta(days=jours)
            s = SignalementAnomalie.objects.create(inspecteur=rng.choice(inspecteurs), commerce=commerce,
                                                   type_anomalie=type_anomalie, description=texte)
            SignalementAnomalie.objects.filter(pk=s.pk).update(date_signalement=date)
            s.date_signalement = date
            premiere = enregistrer_creation(s, s.inspecteur.user)
            HistoriqueStatut.objects.filter(pk=premiere.pk).update(date=date)
            if jours <= FENETRE_JOURS:            # les alertes ne regroupent que les signalements récents
                rattacher_a_alerte(s)

            # traitement : plus un signalement est ancien, plus il a de chances d'être clos
            age = min(jours / 40, 1)
            sort = rng.choices(["NOUVEAU", "EN_COURS", "RESOLU", "REJETE"],
                               weights=[0.05 + 0.6 * (1 - age), 0.2, 0.15 + 0.45 * age, 0.1])[0]
            etapes = {                             # (statut, délai en jours après la création, notes possibles)
                "NOUVEAU": [],
                "EN_COURS": [(S.EN_COURS, rng.uniform(0.2, 2), NOTES_EN_COURS)],
                "RESOLU": [(S.EN_COURS, rng.uniform(0.2, 2), NOTES_EN_COURS), (S.RESOLU, rng.uniform(2, 12), NOTES_RESOLU)],
                "REJETE": [(S.REJETE, rng.uniform(0.5, 5), NOTES_REJETE)],
            }[sort]
            for statut, delai, notes in etapes:
                quand = date + timedelta(days=delai)
                if quand > maintenant:
                    break
                ligne = changer_statut(s, statut, rng.choice(agents), rng.choice(notes))
                if ligne:
                    HistoriqueStatut.objects.filter(pk=ligne.pk).update(date=quand)

            for _ in range(rng.choices([0, 1, 2, 3], weights=[55, 25, 12, 8])[0]):
                c = CommentaireSignalement.objects.create(signalement=s, auteur=rng.choice(auteurs_commentaires),
                                                          texte=rng.choice(COMMENTAIRES))
                CommentaireSignalement.objects.filter(pk=c.pk).update(
                    date_creation=min(maintenant, date + timedelta(days=rng.uniform(0.1, 6))))
                nb_commentaires += 1
            if rng.random() < 0.4:
                for k in range(rng.choice([1, 1, 2, 3])):
                    photo = PhotoSignalement(signalement=s)
                    photo.image.save(f"preuve_{s.pk}_{k + 1}.jpg", ContentFile(image_de_preuve(type_anomalie, s.pk, rng)),
                                     save=True)
                    PhotoSignalement.objects.filter(pk=photo.pk).update(date_ajout=date)
                    nb_photos += 1

        self.stdout.write(self.style.SUCCESS(
            f"{len(plan)} signalements créés ({nb_photos} photos, {nb_commentaires} commentaires). "
            f"Total en base : {SignalementAnomalie.objects.count()} signalements."))
