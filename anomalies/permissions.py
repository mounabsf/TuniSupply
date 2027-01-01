from comptes.models import Role, role_de


def peut_gerer(user, signalement):
    """Modifier / supprimer un signalement : un administrateur, ou l'inspecteur qui l'a enregistré."""
    if not user or not user.is_authenticated:
        return False
    if role_de(user) == Role.ADMIN:
        return True
    return bool(signalement.inspecteur_id and signalement.inspecteur.user_id == user.id)


def peut_traiter(user):
    """Changer le statut de traitement d'un signalement : administrateur ou inspecteur."""
    return role_de(user) in (Role.ADMIN, Role.INSPECTEUR)


def peut_supprimer_commentaire(user, commentaire):
    """Supprimer un commentaire : son auteur ou un administrateur."""
    if not user or not user.is_authenticated:
        return False
    return role_de(user) == Role.ADMIN or commentaire.auteur_id == user.id
