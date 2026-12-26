"""
Règles métier des emprunts.

La disponibilité d'un livre et l'emprunt associé doivent toujours évoluer
ensemble : ces fonctions sont le seul point d'entrée pour les modifier.
"""
from django.db import transaction
from django.utils import timezone

from .models import Emprunt, Livre


class LivreIndisponible(Exception):
    """Le livre est déjà emprunté."""


class EmpruntIntrouvable(Exception):
    """L'utilisateur n'a pas d'emprunt en cours sur ce livre."""


@transaction.atomic
def emprunter_livre(utilisateur, livre, date_retour_prevue):
    # UPDATE conditionnel : si deux requêtes arrivent en même temps, une seule
    # modifie la ligne. Un simple « if livre.disponible » laisserait passer les deux.
    reserve = Livre.objects.filter(pk=livre.pk, disponible=True).update(disponible=False)
    if not reserve:
        raise LivreIndisponible
    livre.disponible = False
    return Emprunt.objects.create(
        utilisateur=utilisateur, livre=livre, date_retour_prevue=date_retour_prevue
    )


@transaction.atomic
def rendre_livre(utilisateur, livre):
    clos = Emprunt.objects.filter(utilisateur=utilisateur, livre=livre, rendu=False).update(
        rendu=True, date_retour_effective=timezone.localdate()
    )
    if not clos:
        raise EmpruntIntrouvable
    Livre.objects.filter(pk=livre.pk).update(disponible=True)
    livre.disponible = True
