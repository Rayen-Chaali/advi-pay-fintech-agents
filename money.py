
# money.py

from decimal import (
    Decimal,
    InvalidOperation,
    Context,
    localcontext
)


# ============================================================
# 1. CONFIGURATION MONETAIRE
# ============================================================

DEVISE = "TND"

MILLIMES_PAR_TND = 1000

PRECISION_MONETAIRE = Decimal("0.001")

MAX_MILLIMES = 10**15

MAX_TND = Decimal("1000000000000")


# ============================================================
# 2. VALIDATION DES MONTANTS EN TND
# ============================================================

def valider_montant_tnd(valeur):

    # Les booleens et les objets non numeriques
    # sont explicitement interdits.

    if type(valeur) not in (
        int,
        float,
        str,
        Decimal
    ):

        raise ValueError(
            "Type de montant invalide."
        )

    try:

        montant = Decimal(str(valeur))

        if not montant.is_finite():

            raise ValueError(
                "Le montant doit etre fini."
            )

        if montant < 0:

            raise ValueError(
                "Le montant ne peut pas etre negatif."
            )

        if montant > MAX_TND:

            raise ValueError(
                "Le montant depasse la limite autorisee."
            )

        # Contexte decimal independant du reste
        # de l'application.

        with localcontext(Context(prec=32)):

            montant_quantifie = montant.quantize(
                PRECISION_MONETAIRE
            )

        # Aucun arrondi financier automatique.

        if montant_quantifie != montant:

            raise ValueError(
                "Le montant doit etre exact au millime."
            )

        return montant_quantifie

    except (InvalidOperation, TypeError) as erreur:

        raise ValueError(
            "Montant monetaire invalide."
        ) from erreur


# ============================================================
# 3. CONVERSION TND VERS MILLIMES
# ============================================================

def tnd_vers_millimes(valeur):

    montant = valider_montant_tnd(
        valeur
    )

    with localcontext(Context(prec=32)):

        millimes = int(
            montant * MILLIMES_PAR_TND
        )

    return millimes


# ============================================================
# 4. VALIDATION DES MILLIMES
# ============================================================

def millimes_valides(valeur):

    return (
        type(valeur) is int
        and 0 <= valeur <= MAX_MILLIMES
    )


# ============================================================
# 5. CONVERSION MILLIMES VERS TND
# ============================================================

def millimes_vers_tnd(millimes):

    if not millimes_valides(millimes):

        raise ValueError(
            "Nombre de millimes invalide."
        )

    partie_entiere = (
        millimes // MILLIMES_PAR_TND
    )

    partie_decimale = (
        millimes % MILLIMES_PAR_TND
    )

    return Decimal(
        f"{partie_entiere}.{partie_decimale:03d}"
    )


# ============================================================
# 6. FORMATAGE DES MONTANTS
# ============================================================

def formater_millimes(millimes):

    if not millimes_valides(millimes):

        raise ValueError(
            "Nombre de millimes invalide."
        )

    partie_entiere = (
        millimes // MILLIMES_PAR_TND
    )

    partie_decimale = (
        millimes % MILLIMES_PAR_TND
    )

    entier_formate = (
        f"{partie_entiere:,}"
        .replace(",", " ")
    )

    return (
        f"{entier_formate},"
        f"{partie_decimale:03d} TND"
    )


def formater_tnd(valeur):

    return formater_millimes(
        tnd_vers_millimes(valeur)
    )
