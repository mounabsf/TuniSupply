from django.conf import settings
from django.db import models


class TypeAnalyse(models.TextChoices):
    DEMANDE = "DEMANDE", "Analyse d'une demande"
    COMPORTEMENT = "COMPORTEMENT", "Comportement potentiellement spéculatif"
    PENURIE = "PENURIE", "Risque de pénurie"


class Niveau(models.TextChoices):
    FAIBLE = "FAIBLE", "Faible"
    MOYEN = "MOYEN", "Moyen"
    ELEVE = "ELEVE", "Élevé"
    CRITIQUE = "CRITIQUE", "Critique"


class AnalyseIA(models.Model):
    """Historique des analyses RÉUSSIES par Gemini (les échecs ne sont pas enregistrés).

    Table indépendante : elle ne modifie aucune table existante. Elle ne contient aucune
    donnée personnelle d'un commerçant (pas de nom, d'adresse ni de coordonnées).
    """
    type_analyse = models.CharField(max_length=15, choices=TypeAnalyse.choices)
    demande = models.ForeignKey("demandes.DemandeAllocation", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="analyses_ia")
    # copies lisibles pour filtrer l'historique même si la donnée d'origine disparaît
    gouvernorat = models.CharField(max_length=100, blank=True)
    produit = models.CharField(max_length=200, blank=True)

    niveau_regles = models.CharField(max_length=10, choices=Niveau.choices)
    score_regles = models.PositiveSmallIntegerField()
    niveau = models.CharField(max_length=10, choices=Niveau.choices)   # niveau retenu (règles + IA)
    score = models.PositiveSmallIntegerField()

    # résumé, motifs, recommandations, légitimité, signaux : voir ia/services.py
    resultat = models.JSONField(default=dict)
    # empreinte des faits envoyés : si elle ne change pas, l'analyse est toujours valable
    empreinte = models.CharField(max_length=64, db_index=True)
    modele = models.CharField(max_length=80, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                 on_delete=models.SET_NULL, related_name="analyses_ia")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le", "-pk"]
        indexes = [models.Index(fields=["type_analyse", "-cree_le"])]
        verbose_name = "analyse IA"
        verbose_name_plural = "analyses IA"

    def __str__(self):
        return f"{self.get_type_analyse_display()} #{self.pk} — {self.get_niveau_display()}"
