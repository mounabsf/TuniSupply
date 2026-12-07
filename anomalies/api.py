from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Value, When
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from comptes.authentication import SessionAuthentication401
from comptes.models import Role, role_de
from comptes.permissions import IsAdminOrInspector

from demandes.models import Commerce, ZoneGeographique

from .models import (Alerte, CommentaireSignalement, Inspecteur, PhotoSignalement,
                     SignalementAnomalie, Urgence)
from .permissions import peut_gerer, peut_supprimer_commentaire, peut_traiter
from .serializers import (FORMATS_PHOTO, MAX_PHOTOS, MAX_TAILLE_PHOTO, AlerteSerializer,
                          ChangementGroupeSerializer, ChangementStatutSerializer, CommentaireSerializer,
                          DoublonSerializer, PhotoSerializer,
                          SignalementDetailSerializer, SignalementSerializer)
from .services import (analyser_liens, changer_statut, changer_statut_groupe, groupes_anomalies,
                       marquer_doublon, resume_des_liens, enregistrer_creation, filtrer_signalements, rattacher_a_alerte,
                       signalements_lies, statistiques_signalements, supprimer_signalement,
                       synchroniser_alertes, trier_signalements)


def fiche_inspecteur(user):
    """Fiche Inspecteur de ce compte (créée si besoin, avec un badge unique)."""
    inspecteur = Inspecteur.objects.filter(user=user).first()
    if inspecteur is None:
        badge, n = f"INSP-{user.pk:04d}", 1
        while Inspecteur.objects.filter(badge_inspecteur=badge).exists():  # badge unique
            n += 1
            badge = f"INSP-{user.pk:04d}-{n}"
        inspecteur = Inspecteur.objects.create(user=user, badge_inspecteur=badge)
    return inspecteur


def inspecteur_de(user):
    """Un signalement marchand n'est pas attribué artificiellement à un administrateur."""
    if role_de(user) in (Role.ADMIN, Role.INSPECTEUR):
        return fiche_inspecteur(user)
    return None


class SignalementPermission(BasePermission):
    """Les commerçants voient leurs signalements; les inspecteurs et admins gèrent le suivi."""
    message = "Seul un administrateur ou l'inspecteur auteur peut modifier ou supprimer ce signalement."

    def has_permission(self, request, view):
        return role_de(request.user) in (Role.ADMIN, Role.INSPECTEUR, Role.COMMERCANT)

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return peut_gerer(request.user, obj)


class PaginationFacultative(PageNumberPagination):
    """Paginée seulement si ?page= est présent : sans ce paramètre la liste reste un simple tableau
    (les pages « Anomalies liées », formulaires, etc. s'en servent telle quelle).
    Avec ?page=2&taille=10 la réponse devient {count, page, pages, results}."""
    page_size = 10
    page_size_query_param = "taille"
    max_page_size = 50

    def paginate_queryset(self, queryset, request, view=None):
        if "page" not in request.query_params:
            return None
        return super().paginate_queryset(queryset, request, view)

    def get_paginated_response(self, data):
        return Response({"count": self.page.paginator.count, "page": self.page.number,
                         "pages": self.page.paginator.num_pages, "results": data})


class SignalementViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                         mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = SignalementSerializer
    authentication_classes = [SessionAuthentication401]   # connexion fournie par le module Comptes
    permission_classes = [SignalementPermission]
    pagination_class = PaginationFacultative

    def get_serializer_class(self):
        return SignalementDetailSerializer if self.action == "retrieve" else SignalementSerializer

    def get_queryset(self):
        qs = (SignalementAnomalie.objects.select_related("commerce__zone", "inspecteur__user")
              .prefetch_related("alertes")
              .annotate(nb_photos_ann=Count("photos", distinct=True),
                        nb_commentaires_ann=Count("commentaires", distinct=True)))
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            qs = qs.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.INSPECTEUR):
            return qs.none()
        if self.action == "retrieve":
            qs = qs.prefetch_related("photos", "commentaires__auteur", "historique__auteur")
        if self.action == "list":   # filtres + tri ne concernent que la liste
            qs = trier_signalements(filtrer_signalements(qs, self.request.query_params),
                                    self.request.query_params.get("tri"))
        return qs

    def objet_sans_droits(self, pk):
        """Le signalement #pk sans contrôle « auteur / admin » : pour commenter ou changer le statut,
        les règles propres à chaque action s'appliquent à la place."""
        return get_object_or_404(self.get_queryset(), pk=pk)

    @transaction.atomic
    def perform_create(self, serializer):
        if role_de(self.request.user) == Role.COMMERCANT:
            commerce = serializer.validated_data.get("commerce")
            if commerce is None or commerce.commercant_id != self.request.user.pk:
                raise PermissionDenied("Vous devez signaler un problème lié à l'un de vos commerces.")
        inspecteur = inspecteur_de(self.request.user)
        signalement = serializer.save(inspecteur=inspecteur)
        enregistrer_creation(signalement, self.request.user)
        rattacher_a_alerte(signalement)

    @transaction.atomic
    def perform_update(self, serializer):
        ancienne_zone = serializer.instance.zone          # avant l'enregistrement
        signalement = serializer.save()
        synchroniser_alertes(signalement, ancienne_zone.pk if ancienne_zone else None)

    @transaction.atomic
    def perform_destroy(self, instance):
        supprimer_signalement(instance)

    # ---------- suivi du traitement ----------
    @action(detail=True, methods=["post"], url_path="statut")
    def statut(self, request, pk=None):
        """Change le statut (Nouveau / En cours / Résolu / Rejeté) : administrateur ou inspecteur."""
        if not peut_traiter(request.user):
            return Response({"detail": "Seul un administrateur ou un inspecteur peut changer le statut."},
                            status=status.HTTP_403_FORBIDDEN)
        signalement = self.objet_sans_droits(pk)
        entree = ChangementStatutSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        with transaction.atomic():
            changer_statut(signalement, entree.validated_data["statut"], request.user,
                           entree.validated_data["note"])
        signalement = self.objet_sans_droits(pk)
        return Response(SignalementDetailSerializer(signalement, context=self.get_serializer_context()).data)

    # ---------- photos de preuve ----------
    @action(detail=True, methods=["post"], url_path="photos", parser_classes=[MultiPartParser, FormParser])
    def ajouter_photos(self, request, pk=None):
        """Ajoute une ou plusieurs photos (champ multipart « images ») : auteur ou administrateur."""
        signalement = self.get_object()     # contrôle « auteur / admin »
        fichiers = request.FILES.getlist("images")
        if not fichiers:
            return Response({"detail": "Aucune image reçue."}, status=400)
        if signalement.photos.count() + len(fichiers) > MAX_PHOTOS:
            return Response({"detail": f"Un signalement accepte au plus {MAX_PHOTOS} photos."}, status=400)
        champ = serializers.ImageField()
        valides = []
        for f in fichiers:
            if f.size > MAX_TAILLE_PHOTO:
                return Response({"detail": f"« {f.name} » dépasse 5 Mo."}, status=400)
            try:
                f = champ.run_validation(f)          # vérifie que c'est une vraie image (Pillow)
            except (serializers.ValidationError, DjangoValidationError):
                return Response({"detail": f"« {f.name} » n'est pas une image valide."}, status=400)
            if f.image.format not in FORMATS_PHOTO:
                return Response({"detail": f"« {f.name} » : formats acceptés JPEG, PNG, WEBP, GIF."}, status=400)
            valides.append(f)
        crees = [PhotoSignalement.objects.create(signalement=signalement, image=f) for f in valides]
        return Response(PhotoSerializer(crees, many=True, context=self.get_serializer_context()).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"photos/(?P<photo_id>\d+)")
    def supprimer_photo(self, request, pk=None, photo_id=None):
        signalement = self.get_object()     # contrôle « auteur / admin »
        photo = get_object_or_404(signalement.photos, pk=photo_id)
        photo.image.delete(save=False)
        photo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ---------- commentaires ----------
    @action(detail=True, methods=["get", "post"], url_path="commentaires")
    def commentaires(self, request, pk=None):
        """Lire / ajouter un commentaire : tout compte connecté."""
        signalement = self.objet_sans_droits(pk)
        ctx = self.get_serializer_context()
        if request.method == "GET":
            qs = signalement.commentaires.select_related("auteur__profil")
            return Response(CommentaireSerializer(qs, many=True, context=ctx).data)
        entree = CommentaireSerializer(data=request.data, context=ctx)
        entree.is_valid(raise_exception=True)
        commentaire = entree.save(signalement=signalement, auteur=request.user)
        return Response(CommentaireSerializer(commentaire, context=ctx).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"commentaires/(?P<commentaire_id>\d+)")
    def supprimer_commentaire(self, request, pk=None, commentaire_id=None):
        signalement = self.objet_sans_droits(pk)
        commentaire = get_object_or_404(signalement.commentaires, pk=commentaire_id)
        if not peut_supprimer_commentaire(request.user, commentaire):
            return Response({"detail": "Seul l'auteur du commentaire ou un administrateur peut le supprimer."},
                            status=status.HTTP_403_FORBIDDEN)
        commentaire.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ---------- anomalies liées ----------
    @action(detail=True, methods=["get"])
    def analyse(self, request, pk=None):
        """Anomalies liées avec score / force / motifs, plus le résumé chiffré du groupe."""
        signalement = self.objet_sans_droits(pk)
        liens = analyser_liens(signalement, queryset=self.get_queryset())
        ctx = self.get_serializer_context()
        liees = []
        for sig, score, force, motifs in liens:
            ligne = dict(SignalementSerializer(sig, context=ctx).data)
            ligne.update(score=score, force=force, motifs=motifs)
            liees.append(ligne)
        return Response({"signalement": SignalementSerializer(signalement, context=ctx).data,
                         "resume": resume_des_liens(signalement, liens), "liees": liees})

    @action(detail=False, methods=["get"])
    def groupes(self, request):
        """Page d'accueil des anomalies liées : alertes de zone, commerces récidivistes, doublons probables."""
        if not peut_traiter(request.user):
            return Response(
                {"detail": "Seul un administrateur ou un inspecteur peut consulter les groupes."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({"peut_traiter": peut_traiter(request.user), **groupes_anomalies()})

    @action(detail=False, methods=["post"], url_path="statut-groupe")
    def statut_groupe(self, request):
        """Même statut pour plusieurs signalements d'un coup : administrateur ou inspecteur."""
        if not peut_traiter(request.user):
            return Response({"detail": "Seul un administrateur ou un inspecteur peut changer le statut."},
                            status=status.HTTP_403_FORBIDDEN)
        entree = ChangementGroupeSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        d = entree.validated_data
        with transaction.atomic():
            n = changer_statut_groupe(d["ids"], d["statut"], request.user, d["note"])
        return Response({"modifies": n})

    @action(detail=True, methods=["post"])
    def doublon(self, request, pk=None):
        """Rejette ce signalement comme doublon d'un autre (motif automatique « Doublon du #N »)."""
        if not peut_traiter(request.user):
            return Response({"detail": "Seul un administrateur ou un inspecteur peut marquer un doublon."},
                            status=status.HTTP_403_FORBIDDEN)
        signalement = self.objet_sans_droits(pk)
        entree = DoublonSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        original = SignalementAnomalie.objects.filter(pk=entree.validated_data["de"]).first()
        if original is None or original.pk == signalement.pk:
            return Response({"de": ["Choisissez un autre signalement existant."]}, status=400)
        with transaction.atomic():
            marquer_doublon(signalement, original, request.user)
        return Response({"id": signalement.pk, "statut": signalement.statut})

    # ---------- valeurs des filtres ----------
    @action(detail=False, methods=["get"])
    def filtres(self, request):
        """Zones et gouvernorats proposés dans les filtres de la liste."""
        zones = ZoneGeographique.objects.order_by("gouvernorat", "nom")
        if role_de(request.user) == Role.COMMERCANT:
            zones = zones.filter(
                pk__in=Commerce.objects.filter(commercant=request.user).values("zone_id")
            )
        return Response({
            "gouvernorats": sorted({z.gouvernorat for z in zones}),
            "zones": [{"id": z.pk, "nom": z.nom, "gouvernorat": z.gouvernorat} for z in zones],
        })

    @action(detail=False, methods=["get"])
    def stats(self, request):
        """Statistiques pour le tableau de bord de la page Anomalies."""
        return Response(statistiques_signalements(queryset=self.get_queryset()))

    @action(detail=True, methods=["get"])
    def liees(self, request, pk=None):
        """Anomalies liées au signalement : même alerte ou même commerce."""
        liees = signalements_lies(self.get_object()).filter(pk__in=self.get_queryset().values("pk"))
        return Response(self.get_serializer(liees, many=True).data)


class AlerteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AlerteSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrInspector]

    def get_queryset(self):
        rang = Case(
            When(niveau_urgence=Urgence.CRITIQUE, then=Value(4)),
            When(niveau_urgence=Urgence.ELEVEE, then=Value(3)),
            When(niveau_urgence=Urgence.MOYENNE, then=Value(2)),
            default=Value(1), output_field=IntegerField(),
        )
        qs = (Alerte.objects.select_related("zone")
              .prefetch_related("signalements__commerce__zone", "signalements__inspecteur__user",
                                "signalements__alertes")
              .annotate(rang=rang).order_by("-rang", "-date_creation"))   # les plus urgentes d'abord
        urgence = self.request.query_params.get("urgence")
        return qs.filter(niveau_urgence=urgence) if urgence else qs

    @action(detail=False, methods=["get"])
    def resume(self, request):
        """Nombre d'alertes par niveau d'urgence."""
        comptes = dict(Alerte.objects.values_list("niveau_urgence").annotate(n=Count("id")))
        return Response({code: comptes.get(code, 0) for code, _ in Urgence.choices})
