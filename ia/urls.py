from django.urls import path

from . import api

urlpatterns = [
    path("ia/statut/", api.StatutIAView.as_view()),
    path("ia/demandes/<int:pk>/analyse/", api.AnalyseDemandeView.as_view()),
    path("ia/comportements/", api.ComportementsView.as_view()),
    path("ia/comportements/analyser/", api.ComportementsAnalyserView.as_view()),
    path("ia/penurie/", api.PenurieView.as_view()),
    path("ia/penurie/analyser/", api.PenurieAnalyserView.as_view()),
    path("ia/synthese/", api.SyntheseView.as_view()),
    path("ia/historique/", api.HistoriqueView.as_view()),
]
