from rest_framework import serializers

from comptes.models import role_de

from .models import (Alerte, CommentaireSignalement, HistoriqueStatut, PhotoSignalement,
                     SignalementAnomalie, StatutSignalement)
from .permissions import peut_gerer, peut_supprimer_commentaire, peut_traiter

# Photos de preuve : au plus 5 par signalement, 5 Mo chacune, formats courants uniquement.
MAX_PHOTOS = 5
MAX_TAILLE_PHOTO = 5 * 1024 * 1024
FORMATS_PHOTO = {"JPEG", "PNG", "WEBP", "GIF"}


def nom_complet(user):
    if user is None:
        return None
    return user.get_full_name() or user.get_username()


class PhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    peut_supprimer = serializers.SerializerMethodField()

    class Meta:
        model = PhotoSignalement
        fields = ["id", "url", "date_ajout", "peut_supprimer"]

    def get_url(self, obj):
        return obj.image.url  # chemin relatif (/media/...), servi via le proxy du frontend

    def get_peut_supprimer(self, obj):
        request = self.context.get("request")
        return bool(request) and peut_gerer(request.user, obj.signalement)


class CommentaireSerializer(serializers.ModelSerializer):
    auteur_nom = serializers.SerializerMethodField()
    auteur_role = serializers.SerializerMethodField()
    peut_supprimer = serializers.SerializerMethodField()

    class Meta:
        model = CommentaireSignalement
        fields = ["id", "texte", "date_creation", "auteur_nom", "auteur_role", "peut_supprimer"]
        read_only_fields = ["date_creation"]

    def get_auteur_nom(self, obj):
        return nom_complet(obj.auteur)

    def get_auteur_role(self, obj):
        return role_de(obj.auteur) if obj.auteur_id else None

    def get_peut_supprimer(self, obj):
        request = self.context.get("request")
        return bool(request) and peut_supprimer_commentaire(request.user, obj)

    def validate_texte(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Le commentaire ne peut pas être vide.")
        return value


class HistoriqueSerializer(serializers.ModelSerializer):
    ancien_label = serializers.SerializerMethodField()
    nouveau_label = serializers.CharField(source="get_nouveau_statut_display", read_only=True)
    auteur_nom = serializers.SerializerMethodField()

    class Meta:
        model = HistoriqueStatut
        fields = ["id", "ancien_statut", "ancien_label", "nouveau_statut", "nouveau_label",
                  "auteur_nom", "note", "date"]

    def get_ancien_label(self, obj):
        return obj.get_ancien_statut_display() if obj.ancien_statut else None

    def get_auteur_nom(self, obj):
        return nom_complet(obj.auteur)


class ChangementStatutSerializer(serializers.Serializer):
    statut = serializers.ChoiceField(choices=StatutSignalement.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate(self, data):
        data["note"] = data.get("note", "").strip()
        if data["statut"] == StatutSignalement.REJETE and not data["note"]:
            raise serializers.ValidationError({"note": "Indiquez le motif du rejet."})
        return data


class ChangementGroupeSerializer(ChangementStatutSerializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=100)


class DoublonSerializer(serializers.Serializer):
    de = serializers.IntegerField(min_value=1)   # numéro du signalement original


class SignalementSerializer(serializers.ModelSerializer):
    type_label = serializers.CharField(source="get_type_anomalie_display", read_only=True)
    commerce_nom = serializers.CharField(source="commerce.nom_boutique", read_only=True, default=None)
    zone_nom = serializers.CharField(source="commerce.zone.nom", read_only=True, default=None)
    gouvernorat = serializers.CharField(source="commerce.zone.gouvernorat", read_only=True, default=None)
    inspecteur_nom = serializers.SerializerMethodField()
    alertes = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    statut_label = serializers.CharField(source="get_statut_display", read_only=True)
    nb_photos = serializers.SerializerMethodField()
    nb_commentaires = serializers.SerializerMethodField()
    peut_modifier = serializers.SerializerMethodField()  # le frontend affiche Modifier / Supprimer selon ce drapeau
    peut_traiter = serializers.SerializerMethodField()   # ... et le changement de statut selon celui-ci

    class Meta:
        model = SignalementAnomalie
        fields = ["id", "type_anomalie", "type_label", "description", "date_signalement",
                  "commerce", "commerce_nom", "zone_nom", "gouvernorat",
                  "inspecteur", "inspecteur_nom", "alertes", "statut", "statut_label",
                  "nb_photos", "nb_commentaires", "peut_modifier", "peut_traiter"]
        read_only_fields = ["date_signalement", "inspecteur", "statut"]

    # nb_photos / nb_commentaires sont annotés dans la liste (1 requête) ; sinon on compte.
    def get_nb_photos(self, obj):
        return obj.nb_photos_ann if hasattr(obj, "nb_photos_ann") else obj.photos.count()

    def get_nb_commentaires(self, obj):
        return (obj.nb_commentaires_ann if hasattr(obj, "nb_commentaires_ann")
                else obj.commentaires.count())

    def get_peut_traiter(self, obj):
        request = self.context.get("request")
        return bool(request) and peut_traiter(request.user)

    def get_peut_modifier(self, obj):
        request = self.context.get("request")
        return bool(request) and peut_gerer(request.user, obj)

    def get_inspecteur_nom(self, obj):
        return str(obj.inspecteur) if obj.inspecteur_id else None

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError("La description est obligatoire.")
        return value.strip()


class SignalementDetailSerializer(SignalementSerializer):
    """Fiche complète d'un signalement : photos, commentaires et historique de traitement."""
    photos = PhotoSerializer(many=True, read_only=True)
    commentaires = CommentaireSerializer(many=True, read_only=True)
    historique = HistoriqueSerializer(many=True, read_only=True)

    class Meta(SignalementSerializer.Meta):
        fields = SignalementSerializer.Meta.fields + ["photos", "commentaires", "historique"]


class AlerteSerializer(serializers.ModelSerializer):
    urgence_label = serializers.CharField(source="get_niveau_urgence_display", read_only=True)
    zone_nom = serializers.CharField(source="zone.nom", read_only=True)
    gouvernorat = serializers.CharField(source="zone.gouvernorat", read_only=True)
    nb_signalements = serializers.SerializerMethodField()
    signalements = SignalementSerializer(many=True, read_only=True)

    class Meta:
        model = Alerte
        fields = ["id", "message", "niveau_urgence", "urgence_label", "date_creation",
                  "zone", "zone_nom", "gouvernorat", "nb_signalements", "signalements"]

    def get_nb_signalements(self, obj):
        return len(obj.signalements.all())  # utilise le prefetch
