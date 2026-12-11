
# tests/test_agents_ameliores.py

import pytest

from agents import (
    finance_agent,
    strategy_agent,
    sales_agent
)


# ============================================================
# 1. FINANCE AGENT
# ============================================================

def creer_dossier_paiement(
    montant,
    quantite=1,
    devise="TND",
    statut="RÉUSSI"
):

    return {
        "ajouts_agents": {
            "Payment_Agent": {
                "statut_paiement": statut,
                "montant_traite": montant,
                "quantite": quantite,
                "devise": devise
            }
        }
    }


def test_revenus_collectifs():

    dossiers = [
        creer_dossier_paiement(2890, 1),
        creer_dossier_paiement(9600, 3)
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["revenus_simules"] == 12490
    assert resultat["inscriptions_payees"] == 4
    assert resultat["panier_moyen"] == 6245

    assert resultat["paiements"]["reussis"] == 2


def test_precision_monetaire():

    dossiers = [
        creer_dossier_paiement("0.001"),
        creer_dossier_paiement("0.002")
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["revenus_simules"] == 0.003


@pytest.mark.parametrize("montant", [
    None,
    True,
    -100,
    float("nan"),
    float("inf"),
    "invalide",
    "100.0001",
    "1000000000001"
])
def test_montant_financier_invalide(montant):

    dossiers = [
        creer_dossier_paiement(montant)
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["revenus_simules"] == 0
    assert resultat["anomalies_financieres"] == 1


def test_devise_invalide():

    dossiers = [
        creer_dossier_paiement(
            3000,
            devise="EUR"
        )
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["revenus_simules"] == 0
    assert resultat["anomalies_financieres"] == 1
    assert resultat["devise"] == "TND"


@pytest.mark.parametrize("quantite", [
    0,
    -1,
    101,
    True,
    3.0
])
def test_quantite_financiere_invalide(quantite):

    dossiers = [
        creer_dossier_paiement(
            2890,
            quantite
        )
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["inscriptions_payees"] == 0
    assert resultat["anomalies_financieres"] == 1


def test_attente_validation_humaine():

    dossiers = [
        {
            "statut_dossier":
                "ATTENTE_VALIDATION_HUMAINE",
            "ajouts_agents": {}
        }
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["paiements"]["en_attente"] == 1
    assert resultat["revenus_simules"] == 0


def test_refus_superviseur():

    dossiers = [
        {
            "statut_dossier": "REFUS_SUPERVISEUR",
            "ajouts_agents": {}
        }
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["refus_superviseur"] == 1
    assert resultat["paiements"]["refuses"] == 0


def test_motif_refus_financier():

    dossiers = [
        creer_dossier_paiement(
            0,
            statut="REFUSÉ_SOLDE_INSUFFISANT"
        )
    ]

    resultat = finance_agent.calculer_metriques(
        dossiers
    )

    assert resultat["paiements"]["refuses"] == 1

    assert resultat["motifs_refus"] == {
        "REFUSÉ_SOLDE_INSUFFISANT": 1
    }


# ============================================================
# 2. STRATEGY AGENT
# ============================================================

@pytest.fixture
def metriques():

    return {
        "interactions": 3,

        "paiements": {
            "reussis": 2,
            "refuses": 1,
            "en_attente": 0
        },

        "inscriptions_payees": 4,

        "anomalies_financieres": 0,

        "motifs_refus": {
            "REFUSÉ_SOLDE_INSUFFISANT": 1
        },

        "devise": "TND"
    }


def test_selection_strategique_valide(
    monkeypatch,
    metriques
):

    monkeypatch.setattr(
        strategy_agent,
        "appeler_llm_json",
        lambda *args: {
            "selection": [
                "PERFORMANCE",
                "INSCRIPTIONS",
                "SOLDE_INSUFFISANT"
            ]
        }
    )

    resultat = (
        strategy_agent.generer_recommandations(
            metriques
        )
    )

    recommandations = resultat["recommendations"]

    assert len(recommandations) == 3

    assert "2 paiement(s)" in (
        recommandations[0]["observation"]
    )

    assert "4 inscription(s)" in (
        recommandations[1]["observation"]
    )


@pytest.mark.parametrize("reponse", [
    None,
    [],
    {},
    {"selection": []},
    {"selection": ["PERFORMANCE"]},
    {
        "selection": [
            "PERFORMANCE",
            "PERFORMANCE",
            "PERFORMANCE"
        ]
    },
    {
        "selection": [
            "PERFORMANCE",
            "INCONNU",
            "SECURITE"
        ]
    },
    {
        "selection": [
            True,
            "PERFORMANCE",
            "SECURITE"
        ]
    },
    {
        "recommendations": [
            {
                "observation": "Revenus inventés",
                "action_suggeree": "Action invalide"
            }
        ]
    }
])
def test_selection_strategique_invalide(
    monkeypatch,
    metriques,
    reponse
):

    monkeypatch.setattr(
        strategy_agent,
        "appeler_llm_json",
        lambda *args: reponse
    )

    candidats = (
        strategy_agent.construire_recommandations(
            metriques
        )
    )

    resultat = (
        strategy_agent.generer_recommandations(
            metriques
        )
    )

    attendu = list(candidats.values())[:3]

    assert resultat["recommendations"] == attendu


def test_panne_groq_strategy(
    monkeypatch,
    metriques
):

    def panne(*args):
        raise RuntimeError("Service indisponible")

    monkeypatch.setattr(
        strategy_agent,
        "appeler_llm_json",
        panne
    )

    resultat = (
        strategy_agent.generer_recommandations(
            metriques
        )
    )

    assert len(resultat["recommendations"]) == 3


def test_strategie_sans_donnees(monkeypatch):

    monkeypatch.setattr(
        strategy_agent,
        "appeler_llm_json",
        lambda *args: None
    )

    resultat = (
        strategy_agent.generer_recommandations({})
    )

    assert len(resultat["recommendations"]) == 3


def test_strategie_qualite_donnees(
    monkeypatch,
    metriques
):

    metriques["anomalies_financieres"] = 2

    monkeypatch.setattr(
        strategy_agent,
        "appeler_llm_json",
        lambda *args: None
    )

    resultat = (
        strategy_agent.generer_recommandations(
            metriques
        )
    )

    assert "2 anomalie(s)" in (
        resultat["recommendations"][0]["observation"]
    )


# ============================================================
# 3. SALES AGENT
# ============================================================

@pytest.mark.parametrize(
    "message, reference",
    [
        ("FORM-IA-PRO", "FORM-IA-PRO"),
        ("form-cyber", "FORM-CYBER"),
        (" FORM-ML ", "FORM-ML"),
        ("form-dl", "FORM-DL"),
        ("Form-LLM", "FORM-LLM")
    ]
)
def test_reference_catalogue_locale(
    monkeypatch,
    message,
    reference
):

    def appel_interdit(*args):

        pytest.fail(
            "Groq ne doit pas être appelé "
            "pour une référence exacte."
        )

    monkeypatch.setattr(
        sales_agent,
        "appeler_llm_json",
        appel_interdit
    )

    resultat = (
        sales_agent.generer_reponse_commerciale(
            message
        )
    )

    assert resultat["offer_id"] == reference
    assert resultat["source"] == "local"
    assert resultat["intent"] == "inquiry"


@pytest.mark.parametrize("message", [
    "FORM-FAUSSE",
    "FORM-IA-PRO FORM-CYBER",
    "Je refuse FORM-CYBER",
    "",
    None,
    True
])
def test_reference_invalide(message):

    assert (
        sales_agent.identifier_reference(message)
        is None
    )


def test_message_commercial_actualise():

    reponse = sales_agent.construire_reponse(
        "FORM-IA-PRO"
    )

    assert "2 890,00 TND" in reponse
    assert "Quantité : 3" in reponse

    assert (
        "Aucun montant collectif n'est calculé"
        not in reponse
    )


def test_panne_groq_sales(monkeypatch):

    def panne(*args):

        raise RuntimeError("Groq indisponible")

    monkeypatch.setattr(
        sales_agent,
        "appeler_llm_json",
        panne
    )

    resultat = (
        sales_agent.generer_reponse_commerciale(
            "Je souhaite une formation en cybersécurité"
        )
    )

    assert resultat["offer_id"] == "FORM-CYBER"
    assert resultat["source"] == "secours"
