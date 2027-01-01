"""
Insertion automatique des données de test dans la base SQLite de TuniSupply.
À placer à côté de manage.py.

Exécution :
    python insert_data.py                 (utilise db.sqlite3)
    python insert_data.py chemin/ma.db    (autre fichier de base)

- Les données existantes sont conservées, les doublons sont évités.
- Les noms de tables sont détectés automatiquement (selon les colonnes),
  donc le script marche même si les apps ne s'appellent pas comme prévu.
- Une seule transaction : en cas d'erreur, rien n'est enregistré.
- Mot de passe de tous les comptes créés : Test1234!
"""

import base64
import hashlib
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timedelta

# ---------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
candidats = [
    sys.argv[1] if len(sys.argv) > 1 else None,
    os.path.join(BASE_DIR, "db.sqlite3"),
    os.path.join(BASE_DIR, "backend", "db.sqlite3"),
]
DB = next((c for c in candidats if c and os.path.exists(c)), None)
if not DB:
    raise SystemExit("Base introuvable. Lance : python insert_data.py chemin/vers/db.sqlite3")

print(f"Base utilisée : {DB}\n")

now_dt = datetime.now()
now = now_dt.strftime("%Y-%m-%d %H:%M:%S.%f")
today = now_dt.date()

conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")
cur = conn.cursor()


# ---------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------
def columns(table):
    return {r[1] for r in cur.execute(f"PRAGMA table_info({table})")}


def find_table(required):
    """Trouve la table qui contient toutes les colonnes demandées."""
    for (name,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        if set(required) <= columns(name):
            return name
    raise SystemExit(f"Table introuvable (colonnes {required}). As-tu lancé 'python manage.py migrate' ?")


AUTO_DATES = ("cree_le", "modifie_le", "created_at", "updated_at", "date", "date_demande",
              "date_signalement", "date_creation", "date_joined")


def insert(table, data):
    cols = columns(table)
    d = {k: v for k, v in data.items() if k in cols}
    for c in AUTO_DATES:
        if c in cols and c not in d:
            d[c] = now
    for c in ("actif", "is_active"):
        if c in cols and c not in d:
            d[c] = 1
    names = ", ".join(d)
    marks = ", ".join("?" for _ in d)
    cur.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", tuple(d.values()))
    return cur.lastrowid


def get_or_create(table, lookup, data=None):
    where = " AND ".join(f"{k} = ?" for k in lookup)
    row = cur.execute(f"SELECT id FROM {table} WHERE {where}", tuple(lookup.values())).fetchone()
    if row:
        return row[0], False
    return insert(table, {**lookup, **(data or {})}), True


def get_or_create_operation(lookup, data):
    table = T["operation"]
    where = " AND ".join(f"{key} = ?" for key in lookup)
    row = cur.execute(
        f"SELECT id_operation FROM {table} WHERE {where}",
        tuple(lookup.values()),
    ).fetchone()
    if row:
        operation_id = normalise_operation_id(row[0])
        return operation_id, False
    operation_id = uuid.uuid4().hex
    insert(table, {
        **lookup,
        **data,
        "lot_auto_genere": data.get("lot_auto_genere", 0),
        "id_operation": operation_id,
    })
    return operation_id, True


def normalise_operation_id(operation_id):
    old_id = str(operation_id)
    new_id = uuid.UUID(old_id).hex
    if old_id == new_id:
        return new_id

    table = T["operation"]
    table_columns = list(columns(table))
    row = cur.execute(
        f"SELECT {', '.join(table_columns)} FROM {table} WHERE id_operation = ?",
        (old_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"Opération logistique introuvable : {old_id}")

    operation_data = dict(zip(table_columns, row))
    operation_data["id_operation"] = new_id
    insert(table, operation_data)
    for link_table, operation_fk in (
        (T["operation_zone"], "operationlogistique_id"),
        (T["operation_ressource"], "operationlogistique_id"),
        (T["operation_demande"], "operationlogistique_id"),
        (T["operation_allocation"], "operation_id"),
    ):
        cur.execute(
            f"UPDATE {link_table} SET {operation_fk} = ? WHERE {operation_fk} = ?",
            (new_id, old_id),
        )
    cur.execute(f"DELETE FROM {table} WHERE id_operation = ?", (old_id,))
    return new_id


def create_link(table, data):
    data = dict(data)
    if "operationlogistique_id" in data:
        data["operationlogistique_id"] = normalise_operation_id(data["operationlogistique_id"])
    where = " AND ".join(f"{key} = ?" for key in data)
    row = cur.execute(
        f"SELECT 1 FROM {table} WHERE {where}",
        tuple(data.values()),
    ).fetchone()
    if row:
        return False
    insert(table, data)
    return True


def make_password(raw):
    """Hash compatible Django (PBKDF2-SHA256)."""
    iterations = 720000
    salt = base64.b64encode(os.urandom(9)).decode()[:12]
    h = hashlib.pbkdf2_hmac("sha256", raw.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(h).decode().strip()}"


# ---------------------------------------------------------------------
# Détection des tables
# ---------------------------------------------------------------------
T = {
    "user": "auth_user",
    "profil": find_table({"user_id", "role", "telephone"}),
    "zone": find_table({"nom", "gouvernorat"}),
    "produit": find_table({"nom", "prix_unitaire_legal"}),
    "commerce": find_table({"nom_boutique", "matricule_fiscale"}),
    "demande": find_table({"score_legitime", "statut", "commerce_id"}),
    "ligne": find_table({"quantite_demandee", "quantite_accordee"}),
    "stock": find_table({"seuil_critique", "commerce_id", "produit_id"}),
    "inspecteur": find_table({"badge_inspecteur"}),
    "signalement": find_table({"type_anomalie", "description"}),
    "alerte": find_table({"niveau_urgence", "message"}),
    "alerte_sig": find_table({"alerte_id", "signalementanomalie_id"}),
    "commentaire": find_table({"signalement_id", "auteur_id", "texte"}),
    "historique": find_table({"signalement_id", "ancien_statut", "nouveau_statut", "auteur_id"}),
    "centre": find_table({"capacite_stockage", "nom"}),
    "ressource": find_table({"id_lot"}),
    "operation": find_table({"id_operation", "date_prevue", "statut_livraison", "itineraire_optimise"}),
    "operation_zone": find_table({"operationlogistique_id", "zonegeographique_id"}),
    "operation_ressource": find_table({"operationlogistique_id", "ressourcesubventionnee_id"}),
    "operation_demande": find_table({"operationlogistique_id", "demandeallocation_id"}),
    "operation_allocation": find_table({"operation_id", "ressource_id", "quantite", "consommee"}),
    "fournisseur": find_table({"nom", "zone_couverte", "capacite_livraison", "statut", "est_archive"}),
    "livraison": find_table({
        "fournisseur_id", "ressource_id", "date_prevue", "date_livraison",
        "quantite_livree", "conforme", "ponctuel",
    }),
    "product": find_table({"sku", "minimum_stock"}),
    "mouvement": find_table({"movement_type", "stock_before"}),
}


def counts():
    return {k: cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for k, t in T.items()}


avant = counts()

try:
    # =================================================================
    # 1. UTILISATEURS + PROFILS
    # =================================================================
    users_data = [
        # username, prénom, nom, email, téléphone, rôle
        ("mouna", "Mouna", "Boussoffara", "mouna@gmail.com", "21600000", "COMMERCANT"),
        ("hanout_ali", "Ali", "Ben Salah", "ali.hanout@gmail.com", "21600001", "COMMERCANT"),
        ("hanout_sara", "Sara", "Trabelsi", "sara.hanout@gmail.com", "21600002", "COMMERCANT"),
        ("hanout_karim", "Karim", "Jlassi", "karim.hanout@gmail.com", "21600003", "COMMERCANT"),
        ("grossiste_nour", "Nour", "Gharbi", "nour.grossiste@gmail.com", "21600004", "GROSSISTE"),
        ("inspecteur_yessin", "Yessin", "Rebai", "yessin.inspecteur@gmail.com", "21600005", "INSPECTEUR"),
        ("inspecteur_amel", "Amel", "Mansouri", "amel.inspecteur@gmail.com", "21600006", "INSPECTEUR"),
    ]
    pwd = make_password("Test1234!")
    U = {}
    for username, fn, ln, email, tel, role in users_data:
        uid, created = get_or_create(
            T["user"], {"username": username},
            {"password": pwd, "is_superuser": 0, "first_name": fn, "last_name": ln,
             "email": email, "is_staff": 0, "is_active": 1})
        U[username] = uid
        get_or_create(T["profil"], {"user_id": uid}, {"role": role, "telephone": tel, "depot_rattachement": ""})
        print(("Utilisateur ajouté : " if created else "Utilisateur déjà existant : ") + username)

    # Le compte admin existant (s'il y en a un) peut aussi posséder des commerces
    row = cur.execute(f"SELECT id FROM {T['user']} WHERE username = 'admin'").fetchone()
    if row:
        U["admin"] = row[0]

    logisticien, created = get_or_create(
        T["user"], {"username": "logisticien_firas"},
        {"password": pwd, "is_superuser": 0, "first_name": "Firas", "last_name": "Lahiani",
         "email": "logisticien.firas@example.test", "is_staff": 0, "is_active": 1})
    U["logisticien_firas"] = logisticien
    get_or_create(
        T["profil"], {"user_id": logisticien},
        {"role": "LOGISTICIEN", "telephone": "21600007", "depot_rattachement": "Centre Tunis Nord"})
    print(("Utilisateur ajouté : " if created else "Utilisateur déjà existant : ") + "logisticien_firas")

    compte_inactif, created = get_or_create(
        T["user"], {"username": "test_inactif"},
        {"password": pwd, "is_superuser": 0, "first_name": "Compte", "last_name": "Inactif",
         "email": "test.inactif@example.test", "is_staff": 0, "is_active": 0})
    get_or_create(
        T["profil"], {"user_id": compte_inactif},
        {"role": "COMMERCANT", "telephone": "21600008", "depot_rattachement": ""})
    print(("Utilisateur ajouté : " if created else "Utilisateur déjà existant : ") + "test_inactif")

    # =================================================================
    # 2. ZONES GÉOGRAPHIQUES
    # =================================================================
    zones_data = [
        ("Tunis Centre", "Tunis"),
        ("Ben Arous", "Ben Arous"),
        ("Sousse Ville", "Sousse"),
        ("Sfax Sud", "Sfax"),
        ("Nabeul Centre", "Nabeul"),
        ("Bizerte Nord", "Bizerte"),
    ]
    Z = {}
    for nom, gouv in zones_data:
        Z[nom], _ = get_or_create(T["zone"], {"nom": nom, "gouvernorat": gouv})
    print(f"Zones : {len(Z)}")

    # =================================================================
    # 3. PRODUITS (modèle demandes.Produit)
    # =================================================================
    produits_data = [
        ("Sucre", "1.200", 100), ("Farine", "0.800", 150), ("Huile", "3.500", 60),
        ("Semoule", "1.000", 120), ("Huile d'olive 1L", "12.000", 30),
        ("Lait", "1.400", 200), ("Riz", "2.200", 80), ("Pâtes", "0.900", 150),
    ]
    P = {}
    for nom, prix, plafond in produits_data:
        P[nom], _ = get_or_create(T["produit"], {"nom": nom},
                                  {
                                      "prix_unitaire_legal": prix,
                                      "plafond_ministere": plafond,
                                      "indisponible_national": 0,
                                      "motif_rupture": "",
                                      "seuil_alerte": 0,
                                      "categorie": "",
                                      "description": "",
                                  })
    print(f"Produits : {len(P)}")

    # =================================================================
    # 4. COMMERCES
    # =================================================================
    commerces_data = [
        # clé, propriétaire, nom boutique, matricule, adresse, zone
        ("c1", "mouna", "Hanout El Baraka", "1234567AAM000", "Avenue Habib Bourguiba", "Tunis Centre"),
        ("c2", "mouna", "Epicerie Ennasr", "1234568AAM001", "Rue de la Liberté", "Ben Arous"),
        ("c3", "hanout_ali", "Hanout Ali", "2234567BAM002", "Rue de la République", "Sousse Ville"),
        ("c4", "hanout_sara", "Alimentation Sara", "3234567CAM003", "Route de Gabès km 3", "Sfax Sud"),
        ("c5", "hanout_karim", "Superette Karim", "4234567DAM004", "Avenue de l'Indépendance", "Nabeul Centre"),
        ("c6", "hanout_ali", "Epicerie du Port", "5234567EAM005", "Rue du Port", "Bizerte Nord"),
        ("batch_a", "mouna", "Epicerie El Wafa", "6234567FAM006", "Rue de la Liberte", "Tunis Centre"),
        ("batch_b", "hanout_ali", "Hanout Bab Souika", "7234567GAM007", "Bab Souika", "Tunis Centre"),
        ("batch_c", "hanout_sara", "Epicerie El Medina", "8234567HAM008", "Rue de la Kasbah", "Tunis Centre"),
        ("overdue", "hanout_karim", "Epicerie El Amal", "9234567JAM009", "Avenue Habib Bourguiba", "Bizerte Nord"),
    ]
    anciens_noms_commerces = {
        "batch_a": "Hanout Test Batch A",
        "batch_b": "Hanout Test Batch B",
        "batch_c": "Hanout Test Batch C",
        "overdue": "Hanout Test Delai 24h",
    }
    C = {}
    for key, owner, nom, mf, adr, zone in commerces_data:
        row = cur.execute(
            f"SELECT id FROM {T['commerce']} WHERE nom_boutique = ?", (nom,)
        ).fetchone()
        ancien_nom = anciens_noms_commerces.get(key)
        if row is None and ancien_nom:
            row = cur.execute(
                f"SELECT id FROM {T['commerce']} WHERE nom_boutique = ?", (ancien_nom,)
            ).fetchone()
            if row:
                C[key] = row[0]
                cur.execute(
                    f"UPDATE {T['commerce']} SET nom_boutique = ?, commercant_id = ?, "
                    "matricule_fiscale = ?, adresse = ?, zone_id = ? WHERE id = ?",
                    (nom, U[owner], mf, adr, Z[zone], C[key]),
                )
                print(f"Commerce renommé et associé à {owner} : {nom}")
                continue
        if row:
            C[key] = row[0]
            cur.execute(
                f"UPDATE {T['commerce']} SET commercant_id = ? WHERE id = ?",
                (U[owner], C[key]),
            )
            print(f"Commerce déjà présent, propriétaire associé à {owner} : {nom}")
        else:
            C[key], _ = get_or_create(
                T["commerce"], {"nom_boutique": nom},
                {"commercant_id": U[owner], "matricule_fiscale": mf,
                 "adresse": adr, "zone_id": Z[zone]})
            print(f"Commerce ajouté et associé à {owner} : {nom}")

    # Si un compte admin existe, on lui donne aussi un commerce pour qu'il voie des données
    if "admin" in U:
        C["c7"], _ = get_or_create(
            T["commerce"], {"nom_boutique": "Hanout Admin"},
            {"commercant_id": U["admin"], "matricule_fiscale": "9999999ZAM009",
             "adresse": "Centre ville", "zone_id": Z["Tunis Centre"]})

    # =================================================================
    # 5. STOCKS DES COMMERCES  (ton module)
    # =================================================================
    stocks_data = [
        # commerce, produit, quantité, seuil critique
        ("c1", "Sucre", 120, 50), ("c1", "Farine", 30, 40), ("c1", "Huile", 15, 20),
        ("c1", "Semoule", 200, 60), ("c1", "Lait", 90, 50),
        ("c2", "Sucre", 45, 50), ("c2", "Riz", 70, 30), ("c2", "Pâtes", 110, 40),
        ("c2", "Huile d'olive 1L", 8, 10),
        ("c3", "Sucre", 300, 80), ("c3", "Farine", 250, 80), ("c3", "Lait", 20, 60),
        ("c4", "Huile", 5, 25), ("c4", "Semoule", 140, 50), ("c4", "Riz", 95, 30),
        ("c5", "Farine", 60, 60), ("c5", "Pâtes", 180, 50), ("c5", "Sucre", 75, 40),
        ("c6", "Lait", 150, 70), ("c6", "Huile d'olive 1L", 25, 10), ("c6", "Riz", 12, 30),
    ]
    n = 0
    for ckey, pnom, qte, seuil in stocks_data:
        _, created = get_or_create(
            T["stock"], {"commerce_id": C[ckey], "produit_id": P[pnom]},
            {"quantite": qte, "seuil_critique": seuil})
        n += created
    if "c7" in C:
        for pnom, qte, seuil in [("Sucre", 100, 40), ("Farine", 25, 30)]:
            get_or_create(T["stock"], {"commerce_id": C["c7"], "produit_id": P[pnom]},
                          {"quantite": qte, "seuil_critique": seuil})
    print(f"Stocks ajoutés : {n}")

    # =================================================================
    # 6. DEMANDES D'ALLOCATION + LIGNES
    # =================================================================
    demandes_data = [
        # commerce, commerçant, statut, score, [(produit, demandé, accordé)]
        ("c1", "mouna", "EN_ATTENTE", 72.5, [("Sucre", 80, 0), ("Farine", 50, 0)]),
        ("c1", "mouna", "ACCEPTEE", 88.0, [("Huile", 40, 40)]),
        ("c2", "mouna", "LIVREE", 91.0, [("Riz", 60, 60), ("Pâtes", 70, 70)]),
        ("c3", "hanout_ali", "REFUSEE", 25.0, [("Sucre", 500, 0)]),
        ("c4", "hanout_sara", "EN_ATTENTE", 64.0, [("Huile", 30, 0), ("Semoule", 40, 0)]),
        ("c5", "hanout_karim", "ACCEPTEE", 79.5, [("Farine", 100, 80)]),
        ("c6", "hanout_ali", "ANNULEE", 50.0, [("Lait", 120, 0)]),
        ("batch_a", "mouna", "EN_ATTENTE", 82.0, [("Sucre", 35, 0), ("Farine", 20, 0)]),
        ("batch_b", "hanout_ali", "EN_ATTENTE", 77.0, [("Riz", 25, 0)]),
        ("batch_c", "hanout_sara", "EN_ATTENTE", 85.0, [("Huile", 15, 0)]),
        ("batch_a", "mouna", "ACCEPTEE", 90.0, [("Pâtes", 18, 18)]),
        ("overdue", "hanout_karim", "ACCEPTEE", 92.0, [("Lait", 30, 30)]),
    ]
    nd = 0
    for ckey, owner, statut, score, lignes in demandes_data:
        did, created = get_or_create(
            T["demande"], {"commerce_id": C[ckey], "commercant_id": U[owner], "statut": statut},
            {"grossiste_id": U["grossiste_nour"] if statut != "EN_ATTENTE" else None,
             "score_legitime": score})
        nd += created
        if created and ckey == "overdue" and statut == "ACCEPTEE":
            ancienne_date = (now_dt - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S.%f")
            if "date_acceptation" in columns(T["demande"]):
                cur.execute(
                    f"UPDATE {T['demande']} SET date_acceptation = ? WHERE id = ?",
                    (ancienne_date, did),
                )
        for pnom, dem, acc in lignes:
            get_or_create(T["ligne"], {"demande_id": did, "produit_id": P[pnom]},
                          {"quantite_demandee": dem, "quantite_accordee": acc})
    print(f"Demandes ajoutées : {nd}")

    # =================================================================
    # 7. INSPECTEURS, SIGNALEMENTS, ALERTES
    # =================================================================
    I = {}
    for username, badge, zone in [("inspecteur_yessin", "INSP-001", "Tunis"),
                                  ("inspecteur_amel", "INSP-002", "Sousse")]:
        I[username], _ = get_or_create(T["inspecteur"], {"badge_inspecteur": badge},
                                       {"user_id": U[username], "zone_intervention": zone})

    signalements_data = [
        ("inspecteur_yessin", "c1", "STOCKAGE_EXCESSIF", "Stock de semoule très supérieur aux besoins habituels."),
        ("inspecteur_yessin", "c2", "PRIX_ABUSIF", "Huile d'olive vendue au-dessus du prix légal."),
        ("inspecteur_amel", "c3", "STOCKAGE_EXCESSIF", "Quantités de sucre anormalement élevées."),
        ("inspecteur_amel", "c6", "PRODUIT_PERIME", "Lots de lait périmés en rayon."),
        ("inspecteur_yessin", "c4", "AUTRE", "Étiquetage des prix absent."),
    ]
    S = []
    for insp, ckey, typ, desc in signalements_data:
        sid, _ = get_or_create(T["signalement"], {"description": desc},
                               {"inspecteur_id": I[insp], "commerce_id": C[ckey],
                                "type_anomalie": typ, "statut": "NOUVEAU"})
        S.append(sid)

    alertes_data = [
        ("Risque de stockage excessif à Tunis", "ELEVEE", "Tunis Centre", [S[0], S[1]]),
        ("Produits périmés détectés à Bizerte", "CRITIQUE", "Bizerte Nord", [S[3]]),
        ("Prix non conformes à Sousse", "MOYENNE", "Sousse Ville", [S[2]]),
    ]
    for msg, niveau, zone, sigs in alertes_data:
        aid, created = get_or_create(T["alerte"], {"message": msg},
                                     {"niveau_urgence": niveau, "zone_id": Z[zone]})
        if created:
            for sid in sigs:
                cur.execute(f"INSERT INTO {T['alerte_sig']} (alerte_id, signalementanomalie_id) VALUES (?, ?)",
                            (aid, sid))

    niveaux_test = {
        "Tunis Centre": "CRITIQUE",
        "Ben Arous": "ELEVEE",
        "Sousse Ville": "MOYENNE",
        "Sfax Sud": "FAIBLE",
    }
    alertes_test = {}
    for zone, niveau in niveaux_test.items():
        message = f"TEST - Alerte {niveau.lower()} - {zone}"
        alertes_test[zone], _ = get_or_create(
            T["alerte"], {"message": message},
            {"niveau_urgence": niveau, "zone_id": Z[zone]},
        )

    signalements_test = [
        ("inspecteur_yessin", "c2", "PRIX_ABUSIF",
         "Signalement test de prix abusif chez Hanout Ennasr.", "NOUVEAU", "Ben Arous"),
        ("inspecteur_amel", "c1", "STOCKAGE_EXCESSIF",
         "Signalement test de stock critique à Tunis Centre.", "EN_COURS", "Tunis Centre"),
        ("inspecteur_amel", "c3", "PRODUIT_PERIME",
         "Signalement test résolu de produit périmé à Sousse.", "RESOLU", "Sousse Ville"),
        ("inspecteur_yessin", "c4", "AUTRE",
         "Signalement test rejeté pour étiquetage à Sfax.", "REJETE", "Sfax Sud"),
        ("inspecteur_yessin", "c2", "PRIX_ABUSIF",
         "Signalement test de prix abusif chez Hanout Ennasr, cas similaire.", "NOUVEAU", "Ben Arous"),
        ("inspecteur_amel", None, "AUTRE",
         "Signalement test sans commerce associé.", "NOUVEAU", None),
    ]
    for insp, ckey, typ, description, statut, zone in signalements_test:
        sid, _ = get_or_create(
            T["signalement"], {"description": description},
            {"inspecteur_id": I[insp], "commerce_id": C[ckey] if ckey else None,
             "type_anomalie": typ, "statut": statut},
        )
        if zone:
            create_link(T["alerte_sig"], {
                "alerte_id": alertes_test[zone],
                "signalementanomalie_id": sid,
            })
        get_or_create(
            T["historique"],
            {"signalement_id": sid, "ancien_statut": "", "nouveau_statut": "NOUVEAU",
             "note": "Déclaration initiale de démonstration"},
            {"auteur_id": U[insp]},
        )
        if statut != "NOUVEAU":
            if statut == "RESOLU":
                get_or_create(
                    T["historique"],
                    {"signalement_id": sid, "ancien_statut": "NOUVEAU",
                     "nouveau_statut": "EN_COURS", "note": "Prise en charge de démonstration"},
                    {"auteur_id": U[insp]},
                )
            ancien = "EN_COURS" if statut == "RESOLU" else "NOUVEAU"
            note = "Traitement de démonstration terminé" if statut == "RESOLU" else "Rejet de démonstration"
            get_or_create(
                T["historique"],
                {"signalement_id": sid, "ancien_statut": ancien, "nouveau_statut": statut, "note": note},
                {"auteur_id": U[insp]},
            )
        get_or_create(
            T["commentaire"],
            {"signalement_id": sid, "auteur_id": U["grossiste_nour"],
             "texte": "Commentaire de démonstration pour tester le suivi."},
        )
    print("Inspecteurs, signalements et alertes : OK")

    # =================================================================
    # 8. CENTRES DE DISTRIBUTION + RESSOURCES SUBVENTIONNÉES
    # =================================================================
    centres_data = [
        ("Centre Tunis Nord", "Zone industrielle Ariana", 50000),
        ("Centre Sfax", "Route de Tunis km 8, Sfax", 35000),
        ("Centre Sousse", "Zone industrielle Sidi Abdelhamid", 28000),
    ]
    CD = {}
    for nom, adr, cap in centres_data:
        CD[nom], _ = get_or_create(T["centre"], {"nom": nom},
                                   {"adresse": adr, "capacite_stockage": cap})

    ressources_data = [
        # n° lot, centre, type, quantité, péremption (jours), prix achat, conforme
        ("LOT-001", "Centre Tunis Nord", "Sucre", 12000, 365, "0.900", 1),
        ("LOT-002", "Centre Tunis Nord", "Farine", 15000, 200, "0.600", 1),
        ("LOT-003", "Centre Sfax", "Huile", 6000, 180, "2.800", 1),
        ("LOT-004", "Centre Sfax", "Semoule", 8000, 90, "0.750", 0),
        ("LOT-005", "Centre Sousse", "Lait", 9000, -10, "1.100", 1),
        ("LOT-006", "Centre Sousse", "Riz", 7000, 400, "1.700", 1),
    ]
    for lot, centre, typ, qte, jours, prix, conf in ressources_data:
        get_or_create(T["ressource"], {"id_lot": lot},
                      {"centre_id": CD[centre], "type_ressource": typ, "quantite_totale_lot": qte,
                       "date_peremption": (today + timedelta(days=jours)).isoformat(),
                       "prix_achat_etat": prix, "conforme": conf})
    print("Centres et ressources : OK")

    def create_operation_allocation(operation_id, lot_id, statut):
        deja_presente = cur.execute(
            f"SELECT 1 FROM {T['operation_allocation']} "
            "WHERE operation_id = ? AND ressource_id = ?",
            (operation_id, lot_id),
        ).fetchone()
        if deja_presente:
            return

        consommee = statut == "TERMINEE"
        create_link(T["operation_allocation"], {
            "operation_id": operation_id,
            "ressource_id": lot_id,
            "quantite": "1.00",
            "consommee": int(consommee),
        })
        if consommee:
            cur.execute(
                f"UPDATE {T['ressource']} "
                "SET quantite_totale_lot = quantite_totale_lot - 1 "
                "WHERE id = ?",
                (lot_id,),
            )

    # =================================================================
    # 9. PRODUCT + MOUVEMENTS DE STOCK (module du camarade)
    # =================================================================
    products_data = [
        ("SKU-001", "Sucre 1kg", "Épicerie", "Sucre blanc en poudre", "1.20", 500, 100),
        ("SKU-002", "Farine 1kg", "Épicerie", "Farine de blé", "0.80", 80, 100),
        ("SKU-003", "Huile 1L", "Huiles", "Huile végétale", "3.50", 300, 60),
        ("SKU-004", "Semoule 1kg", "Épicerie", "Semoule fine", "1.00", 40, 50),
    ]
    PR = {}
    for sku, name, cat, desc, prix, qte, mini in products_data:
        PR[sku], _ = get_or_create(T["product"], {"sku": sku},
                                   {"name": name, "category": cat, "description": desc,
                                    "unit_price": prix, "quantity": qte, "minimum_stock": mini})

    mouvements_data = [
        ("SKU-001", "in", 500, 0, 500, "Réception initiale"),
        ("SKU-002", "in", 150, 0, 150, "Réception initiale"),
        ("SKU-002", "out", -70, 150, 80, "Vente en gros"),
        ("SKU-003", "in", 300, 0, 300, "Réception initiale"),
        ("SKU-004", "in", 60, 0, 60, "Réception initiale"),
        ("SKU-004", "adjustment", -20, 60, 40, "Ajustement après inventaire"),
    ]
    for sku, typ, qte, avant_, apres_, motif in mouvements_data:
        get_or_create(T["mouvement"], {"product_id": PR[sku], "movement_type": typ, "reason": motif},
                      {"quantity": qte, "stock_before": avant_, "stock_after": apres_})
    print("Product et mouvements : OK")

    # =================================================================
    # 10. FOURNISSEURS + HISTORIQUE DE LIVRAISON
    # =================================================================
    fournisseurs_data = [
        ("Tunis Agro Distribution", "Tunis", 5000, "ACTIF", False,
         [(5, 1200, True, True), (12, 900, True, True), (20, 1500, True, True)]),
        ("Cap Bon Cereales", "Ben Arous", 3000, "SOUS_SURVEILLANCE", False,
         [(3, 800, True, True), (9, 600, False, True), (16, 1100, True, False)]),
        ("Sahel Logistique Alimentaire", "Sousse", 1800, "SUSPENDU", False,
         [(30, 400, False, False)]),
        ("Sfax Approvisionnement", "Sfax", 2500, "ACTIF", False, []),
        ("Nord Distribution Alimentaire", "Nabeul", 1000, "INACTIF", True,
         [(45, 250, True, True)]),
    ]
    anciens_noms_fournisseurs = {
        "Tunis Agro Distribution": "Fournisseur Test Fiable",
        "Cap Bon Cereales": "Fournisseur Test Surveillance",
        "Sahel Logistique Alimentaire": "Fournisseur Test Suspendu",
        "Sfax Approvisionnement": "Fournisseur Test Sans Historique",
        "Nord Distribution Alimentaire": "Fournisseur Test Archive",
    }
    fournisseurs_par_nom = {}
    for nom, zone, capacite, statut, archive, livraisons in fournisseurs_data:
        row = cur.execute(
            f"SELECT id FROM {T['fournisseur']} WHERE nom = ?", (nom,)
        ).fetchone()
        ancien_nom = anciens_noms_fournisseurs[nom]
        if row is None:
            row = cur.execute(
                f"SELECT id FROM {T['fournisseur']} WHERE nom = ?", (ancien_nom,)
            ).fetchone()
            if row:
                fournisseur_id = row[0]
                cur.execute(
                    f"UPDATE {T['fournisseur']} SET nom = ?, zone_couverte = ?, "
                    "capacite_livraison = ?, statut = ?, est_archive = ?, "
                    "date_archivage = ? WHERE id = ?",
                    (nom, zone, capacite, statut, int(archive),
                     now if archive else None, fournisseur_id),
                )
            else:
                fournisseur_id, _ = get_or_create(
                    T["fournisseur"], {"nom": nom},
                    {"zone_couverte": zone, "capacite_livraison": capacite, "statut": statut,
                     "est_archive": int(archive), "date_archivage": now if archive else None},
                )
        else:
            fournisseur_id = row[0]
        fournisseurs_par_nom[nom] = fournisseur_id
        for jours, quantite, conforme, ponctuel in livraisons:
            date_livraison = (today - timedelta(days=jours)).isoformat()
            get_or_create(
                T["livraison"],
                {"fournisseur_id": fournisseur_id, "date_livraison": date_livraison,
                 "quantite_livree": quantite},
                {"conforme": int(conforme), "ponctuel": int(ponctuel)},
            )
    fournisseurs_par_lot = {
        "LOT-001": "Tunis Agro Distribution",
        "LOT-002": "Cap Bon Cereales",
        "LOT-003": "Sfax Approvisionnement",
        "LOT-004": "Sfax Approvisionnement",
        "LOT-005": "Nord Distribution Alimentaire",
        "LOT-006": "Tunis Agro Distribution",
    }
    for id_lot, nom_fournisseur in fournisseurs_par_lot.items():
        ressource = cur.execute(
            f"SELECT id, quantite_totale_lot, conforme, date_peremption "
            f"FROM {T['ressource']} WHERE id_lot = ?",
            (id_lot,),
        ).fetchone()
        if ressource is None:
            continue
        ressource_id, quantite, conforme, date_peremption = ressource
        deja_liee = cur.execute(
            f"SELECT 1 FROM {T['livraison']} WHERE ressource_id = ?",
            (ressource_id,),
        ).fetchone()
        if deja_liee:
            continue
        date_peremption = datetime.strptime(date_peremption, "%Y-%m-%d").date()
        date_livraison = min(today - timedelta(days=15), date_peremption - timedelta(days=1))
        insert(T["livraison"], {
            "fournisseur_id": fournisseurs_par_nom[nom_fournisseur],
            "ressource_id": ressource_id,
            "date_prevue": date_livraison.isoformat(),
            "date_livraison": date_livraison.isoformat(),
            "quantite_livree": quantite,
            "conforme": conforme,
            "ponctuel": 1,
        })
    print("Fournisseurs et historiques de livraison : OK")

    # =================================================================
    # 11. OPÉRATIONS LOGISTIQUES + ZONES + LOTS TRANSPORTÉS
    # =================================================================
    tournees_data = [
        ("Tournée Tunis et Ben Arous", "Centre Tunis Nord", ["LOT-001", "LOT-002"],
         ["Tunis Centre", "Ben Arous"], 1),
        ("Tournée Sousse et Bizerte", "Centre Sousse", ["LOT-006"],
         ["Sousse Ville", "Bizerte Nord"], 2),
        ("Tournée Sfax", "Centre Sfax", ["LOT-003"],
         ["Sfax Sud"], 3),
    ]
    n = 0
    for itineraire, centre_nom, lots, zones, jours in tournees_data:
        operation_id, created = get_or_create_operation(
            {"itineraire_optimise": itineraire},
            {
                "date_prevue": (today + timedelta(days=jours)).isoformat(),
                "logisticien_id": U["logisticien_firas"],
                "centre_depart_id": CD[centre_nom],
                "statut_livraison": "PLANIFIEE",
            },
        )
        n += created
        for zone in zones:
            create_link(T["operation_zone"], {
                "operationlogistique_id": operation_id,
                "zonegeographique_id": Z[zone],
            })
        for lot in lots:
            lot_id = cur.execute(
                f"SELECT id FROM {T['ressource']} WHERE id_lot = ?", (lot,)
            ).fetchone()[0]
            create_link(T["operation_ressource"], {
                "operationlogistique_id": operation_id,
                "ressourcesubventionnee_id": lot_id,
            })
            lot_data = cur.execute(
                f"SELECT conforme, date_peremption FROM {T['ressource']} WHERE id = ?",
                (lot_id,),
            ).fetchone()
            conforme, date_peremption = lot_data
            if conforme and date_peremption >= today.isoformat():
                create_operation_allocation(operation_id, lot_id, "PLANIFIEE")
    print(f"Opérations logistiques ajoutées ou déjà présentes : {n}")

    operations_test = [
        ("TEST - Proposition active avec stock", "Centre Tunis Nord", ["LOT-001"],
         ["Tunis Centre"], 4, "PLANIFIEE", 1, logisticien),
        ("TEST - Operation planifiee a demarrer", "Centre Sousse", ["LOT-006"],
         ["Sousse Ville"], 5, "PLANIFIEE", None, logisticien),
        ("TEST - Operation planifiee sans stock utilisable", "Centre Sfax", ["LOT-004"],
         ["Sfax Sud"], 6, "PLANIFIEE", None, logisticien),
        ("TEST - Operation planifiee sans assignation", None, [],
         ["Ben Arous"], 7, "PLANIFIEE", None, None),
        ("TEST - Operation en cours a terminer", "Centre Sfax", ["LOT-003"],
         ["Sfax Sud"], 8, "EN_COURS", None, logisticien),
        ("TEST - Operation terminee", "Centre Tunis Nord", ["LOT-002"],
         ["Tunis Centre"], 9, "TERMINEE", None, logisticien),
        ("TEST - Operation annulee", "Centre Sousse", [],
         ["Bizerte Nord"], 10, "ANNULEE", None, logisticien),
    ]
    operations_test_creees = 0
    for itineraire, centre_nom, lots, zones, jours, statut, ordre, logisticien_id in operations_test:
        operation_id, created = get_or_create_operation(
            {"itineraire_optimise": itineraire},
            {
                "date_prevue": (today + timedelta(days=jours)).isoformat(),
                "ordre_planifie": ordre,
                "logisticien_id": logisticien_id,
                "centre_depart_id": CD[centre_nom] if centre_nom else None,
                "statut_livraison": statut,
            },
        )
        operations_test_creees += created
        for zone in zones:
            create_link(T["operation_zone"], {
                "operationlogistique_id": operation_id,
                "zonegeographique_id": Z[zone],
            })
        for lot in lots:
            lot_id = cur.execute(
                f"SELECT id FROM {T['ressource']} WHERE id_lot = ?", (lot,)
            ).fetchone()[0]
            create_link(T["operation_ressource"], {
                "operationlogistique_id": operation_id,
                "ressourcesubventionnee_id": lot_id,
            })
            lot_data = cur.execute(
                f"SELECT conforme, date_peremption FROM {T['ressource']} WHERE id = ?",
                (lot_id,),
            ).fetchone()
            conforme, date_peremption = lot_data
            if conforme and date_peremption >= today.isoformat():
                create_operation_allocation(operation_id, lot_id, statut)
    print(f"Opérations de test ajoutées ou déjà présentes : {operations_test_creees}")

    conn.commit()
    print("\n========================================")
    print("       INSERTION TERMINEE AVEC SUCCES")
    print("========================================")

except Exception as exc:
    conn.rollback()
    print("\nERREUR : aucune modification de cette transaction n'a été conservée.")
    print(exc)
    conn.close()
    raise SystemExit(1)


# ---------------------------------------------------------------------
# Résultats
# ---------------------------------------------------------------------
apres = counts()
print("\nNombre d'enregistrements avant et après :\n")
for k, t in T.items():
    print(f"{t:40} {avant[k]:>5} -> {apres[k]:>5}")

conn.close()
print("\nConnexion SQLite fermée.")
print("Mot de passe des comptes créés : Test1234!")
