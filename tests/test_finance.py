
import pytest

from agents.finance_agent import calculer_metriques


# ============================================================
# 1. GENERATION DE DOSSIERS FICTIFS
# ============================================================

def creer_dossier(statut=None, montant=0.0,
                  interest=None, objection=None):

    return {
        "ajouts_agents": {
            "Payment_Agent": {
                "statut_paiement": statut,
                "montant_traite": montant
            },
            "Customer_Intelligence": {
                "interest": interest,
                "objections": objection
            }
        }
    }


# ============================================================
# 2. ABSENCE DE DONNEES
# ============================================================

def test_aucun_dossier():

    resultat = calculer_metriques([])

    assert resultat["interactions"] == 0
    assert resultat["revenus_simules"] == 0.0
    assert resultat["panier_moyen"] == 0.0
    assert resultat["taux_conversion_pourcentage"] == 0.0
    assert resultat["taux_refus_pourcentage"] == 0.0
    assert resultat["taux_reussite_pourcentage"] == 0.0


# ============================================================
# 3. PAIEMENT REUSSI
# ============================================================

def test_paiement_reussi():

    dossiers = [
        creer_dossier("RÉUSSI", 3100.0)
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["paiements"]["reussis"] == 1
    assert resultat["revenus_simules"] == 3100.0
    assert resultat["panier_moyen"] == 3100.0
    assert resultat["taux_conversion_pourcentage"] == 100.0


# ============================================================
# 4. DIFFERENTS TYPES DE REFUS
# ============================================================

@pytest.mark.parametrize("statut", [
    "REFUSÉ",
    "REFUSÉ_SOLDE_INSUFFISANT",
    "REFUSÉ_NON_APPROUVÉ"
])
def test_paiement_refuse(statut):

    dossiers = [
        creer_dossier(statut)
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["paiements"]["refuses"] == 1
    assert resultat["paiements"]["reussis"] == 0
    assert resultat["revenus_simules"] == 0.0
    assert resultat["taux_refus_pourcentage"] == 100.0
    assert resultat["motifs_refus"][statut] == 1


# ============================================================
# 5. PAIEMENT EN ATTENTE
# ============================================================

def test_paiement_en_attente():

    resultat = calculer_metriques([
        creer_dossier("EN_ATTENTE")
    ])

    assert resultat["paiements"]["en_attente"] == 1
    assert resultat["paiements"]["finalises"] == 0
    assert resultat["taux_reussite_pourcentage"] == 0.0
    assert resultat["taux_refus_pourcentage"] == 0.0


# ============================================================
# 6. SCENARIO MULTI-DOSSIERS
# ============================================================

def test_metriques_globales():

    dossiers = [
        creer_dossier("RÉUSSI", 3000.0)
        for _ in range(6)
    ]

    dossiers.extend([
        creer_dossier("REFUSÉ_SOLDE_INSUFFISANT"),
        creer_dossier("REFUSÉ_NON_APPROUVÉ"),
        creer_dossier("EN_ATTENTE"),
        creer_dossier("EN_ATTENTE")
    ])

    resultat = calculer_metriques(dossiers)

    assert resultat["interactions"] == 10
    assert resultat["paiements"]["reussis"] == 6
    assert resultat["paiements"]["refuses"] == 2
    assert resultat["paiements"]["en_attente"] == 2
    assert resultat["paiements"]["finalises"] == 8

    assert resultat["revenus_simules"] == 18000.0
    assert resultat["panier_moyen"] == 3000.0

    assert resultat["taux_conversion_pourcentage"] == 60.0
    assert resultat["taux_reussite_pourcentage"] == 75.0
    assert resultat["taux_refus_pourcentage"] == 25.0


# ============================================================
# 7. PROSPECTS INTERESSES
# ============================================================

@pytest.mark.parametrize("interest, attendu", [
    ("High", 1),
    ("Élevé", 1),
    ("Moyen", 1),
    ("Low", 0),
    (None, 0)
])
def test_prospects_interesses(interest, attendu):

    resultat = calculer_metriques([
        creer_dossier(interest=interest)
    ])

    assert resultat["prospects_interesses"] == attendu


# ============================================================
# 8. ANALYSE DES OBJECTIONS
# ============================================================

def test_objections():

    dossiers = [
        creer_dossier(objection="Prix trop élevé"),
        creer_dossier(objection="Manque de temps"),
        creer_dossier(objection=None)
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["objections_recueillies"] == [
        "Prix trop élevé",
        "Manque de temps"
    ]


# ============================================================
# 9. REPARTITION DES MOTIFS DE REFUS
# ============================================================

def test_motifs_refus():

    dossiers = [
        creer_dossier("REFUSÉ_SOLDE_INSUFFISANT"),
        creer_dossier("REFUSÉ_SOLDE_INSUFFISANT"),
        creer_dossier("REFUSÉ_NON_APPROUVÉ")
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["motifs_refus"] == {
        "REFUSÉ_SOLDE_INSUFFISANT": 2,
        "REFUSÉ_NON_APPROUVÉ": 1
    }


# ============================================================
# 10. DOSSIER SANS AGENTS
# ============================================================

def test_dossier_vide():

    resultat = calculer_metriques([{}])

    assert resultat["interactions"] == 1
    assert resultat["paiements"]["reussis"] == 0
    assert resultat["paiements"]["refuses"] == 0
    assert resultat["revenus_simules"] == 0.0


# ============================================================
# 11. EXCLUSION DES MONTANTS REFUSES
# ============================================================

def test_revenus_uniquement_paiements_reussis():

    dossiers = [
        creer_dossier("RÉUSSI", 3100.0),
        creer_dossier("REFUSÉ", 2500.0),
        creer_dossier("EN_ATTENTE", 2950.0)
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["revenus_simules"] == 3100.0
    assert resultat["panier_moyen"] == 3100.0


# ============================================================
# 12. ARRONDI DES INDICATEURS
# ============================================================

def test_arrondi_indicateurs():

    dossiers = [
        creer_dossier("RÉUSSI", 2890.0),
        creer_dossier("REFUSÉ"),
        creer_dossier("REFUSÉ")
    ]

    resultat = calculer_metriques(dossiers)

    assert resultat["taux_conversion_pourcentage"] == 33.33
    assert resultat["taux_refus_pourcentage"] == 66.67
    assert resultat["taux_reussite_pourcentage"] == 33.33
