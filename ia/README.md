# Module IA — analyses assistées par Google Gemini (Sprint 3)

Application Django `ia` : service Gemini centralisé (US 8.5), détection des comportements
potentiellement spéculatifs (US 9.1), analyse d'une demande d'allocation et risque de pénurie régional.

## Principes

- **Django est le seul composant qui parle à Gemini.** La clé n'est jamais envoyée au navigateur,
  jamais écrite dans le code, les logs, les réponses d'API ni l'interface.
- **Les chiffres viennent de Django, pas de l'IA.** `ia/indicateurs.py` calcule un score déterministe
  (0-100) à partir des données réelles ; Gemini interprète, explique et recommande. Il peut **relever** le
  niveau de risque, jamais le descendre sous celui des règles.
- **L'IA ne décide jamais** : aucune demande n'est acceptée ou refusée automatiquement. Un comportement
  suspect n'est pas une fraude ; l'administrateur ou l'inspecteur décide.
- **Anonymisation obligatoire** : Gemini ne reçoit ni nom, ni adresse, ni téléphone, ni e-mail, ni
  identifiant de base, ni coordonnées GPS, ni texte libre. Seulement produits, quantités, plafonds, stocks,
  gouvernorat, compteurs d'historique, signaux chiffrés et références temporaires (D1, C1, R1…).
  Ces références sont retraduites en libellés neutres (« la demande n°54 ») avant stockage et affichage.
- **L'application reste utilisable sans Gemini** (clé absente, quota, réseau) : les indicateurs chiffrés
  répondent toujours, avec `ia_disponible: false` et un message d'erreur sans donnée sensible.
- Aucune dépendance ajoutée : transport REST via `urllib`. Pas de ML local, de LangChain, de MCP ni d'autre fournisseur.

## Configuration (`.env`, à la racine, ignoré par git)

| Variable | Rôle | Défaut |
|---|---|---|
| `GEMINI_API_KEY` | Clé Google AI Studio — **à saisir vous-même** | *(vide : IA désactivée)* |
| `GEMINI_MODEL` | Modèle utilisé | `gemini-3.1-flash-lite` |
| `GEMINI_TIMEOUT_SECONDS` | Délai maximal d'un appel | `30` |
| `GEMINI_MAX_RETRIES` | Nouvelles tentatives (erreurs temporaires) | `1` |

`.env.example` (versionné) ne contient que ces noms. Les modèles `gemini-2.5-*` répondent 404 avec la clé
testée : la liste réelle s'obtient avec `python manage.py ia_check --modeles`.

## Lancer

```bash
python manage.py migrate ia          # crée uniquement la table ia_analyseia (additive)
python manage.py ia_check            # teste la connexion (n'affiche jamais la clé)
python manage.py ia_check --modeles  # liste les modèles utilisables
python manage.py runserver           # puis, dans frontend/ : npm run dev
```

## Rôles (alignés sur `comptes.models.Role`, voir `ia/permissions.py`)

| Fonctionnalité | ADMIN | INSPECTEUR | GROSSISTE | LOGISTICIEN | COMMERCANT |
|---|:-:|:-:|:-:|:-:|:-:|
| Centre d'analyse, historique, analyse d'une demande | ✔ | ✔ | ✔ | | |
| Comportements suspects | ✔ | ✔ | | | |
| Risque de pénurie | ✔ | ✔ | ✔ | ✔ | |
| Statut de configuration IA | ✔ | | | | |

Identité du commerçant, adresse et auteur d'une analyse : **administrateur uniquement**.

## Endpoints (session + CSRF, 401 si anonyme, 403 si rôle non autorisé)

| Méthode | URL | Description |
|---|---|---|
| GET | `/api/ia/statut/` | Configuration (clé jamais renvoyée) |
| GET / POST | `/api/ia/demandes/<id>/analyse/` | Lire / lancer l'analyse d'une demande. POST `{"forcer": true}` ignore le cache |
| GET | `/api/ia/comportements/?statut=&produit=&gouvernorat=&niveau=&limite=` | Classement par règles, sans appel Gemini |
| POST | `/api/ia/comportements/analyser/` | Un seul appel Gemini sur les demandes les plus suspectes (max 10) |
| GET | `/api/ia/penurie/?produit=&gouvernorat=&niveau=` | Risque par gouvernorat × produit + positions GPS réelles moyennes |
| POST | `/api/ia/penurie/analyser/` | Interprétation Gemini des couples à risque (max 12) |
| GET | `/api/ia/synthese/` | KPI du centre d'analyse |
| GET | `/api/ia/historique/?type=&produit=&gouvernorat=&niveau=&limite=` | Analyses enregistrées |

Les GET ne consomment jamais le quota Gemini. Les POST sont limités à 60/heure (`ia_analyse`).
Les paramètres invalides renvoient 400.

Exemple (réponse abrégée de `POST /api/ia/demandes/54/analyse/`) :

```json
{
  "demande": {"id": 54, "statut": "EN_ATTENTE", "commerce": {"gouvernorat": "Tunis"}},
  "indicateurs": {"score_regles": 65, "niveau_regles": "ELEVE", "signaux": [...], "donnees_manquantes": [...]},
  "analyse": {"niveau": "ELEVE", "score": 65, "legitimite": "A_VERIFIER", "resume": "...",
              "motifs": ["..."], "recommandations": ["..."], "a_jour": true},
  "ia_disponible": true, "erreur": null
}
```

Si Gemini échoue : HTTP 200, `ia_disponible: false`, `erreur: {"code": "QUOTA", "message": "..."}`
(codes : `CLE_ABSENTE`, `CLE_INVALIDE`, `QUOTA`, `TIMEOUT`, `RESEAU`, `SERVICE`, `MODELE`, `REPONSE_*`).

## Architecture

```
ia/gemini_client.py   unique accès Gemini (clé en en-tête, erreurs typées, retries, JSON strict)
ia/prompts/           un module par fonctionnalité + règles communes (version = invalidation du cache)
ia/schemas.py         validation stricte des réponses (niveaux, scores, références inconnues écartées)
ia/indicateurs.py     règles chiffrées déterministes (demande, comportements, pénurie)
ia/anonymisation.py   faits envoyés + pseudonymes temporaires
ia/services.py        orchestration : cache 24 h par empreinte des faits, mode dégradé, filtrage par rôle
ia/api.py, urls.py    vues DRF, permissions, throttling, validation des paramètres
ia/models.py          AnalyseIA (analyses réussies uniquement)
frontend/src/pages/{IntelligenceCentre,AnalyseComportements,AnalyseDemande,RisquePenurie}.jsx
frontend/src/components/ia/   badges, filtres, carte Leaflet des gouvernorats
```

Limites assumées (affichées dans l'interface) : pas de ventes enregistrées → couverture en jours non
calculable ; centres de distribution sans gouvernorat → stock central national seulement ; les
réservations logistiques ne sont pas déduites (branche sans le code de `main`).

## Tests

`python manage.py test ia` → 118 tests (client Gemini simulé, aucun appel réseau) : client et erreurs,
validation des schémas, règles chiffrées, services (cache, anonymisation, mode dégradé), API (matrice
des rôles, validation, absence de la clé dans les réponses, throttling, commande `ia_check`).
