
import json
import pytest

from database import CATALOGUE_FICTIF
from agents import sales_agent as sales


# ============================================================
# 1. ISOLATION DE GROQ
# ============================================================

@pytest.fixture(autouse=True)
def isoler_llm(monkeypatch):

    def appel_interdit(*args, **kwargs):
        pytest.fail("Appel réel à Groq interdit")

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        appel_interdit
    )


# ============================================================
# 2. VERIFICATION DES PRIX DU CATALOGUE
# ============================================================

@pytest.mark.parametrize(
    "offre_id, prix_attendu",
    [
        ("FORM-IA-PRO", "2 890,00 TND"),
        ("FORM-CYBER", "3 200,00 TND"),
        ("FORM-ML", "2 950,00 TND"),
        ("FORM-DL", "3 100,00 TND"),
        ("FORM-LLM", "2 500,00 TND")
    ]
)
def test_prix_catalogue(
    monkeypatch, offre_id, prix_attendu
):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: {
            "intent": "purchase_intent",
            "offer_id": offre_id
        }
    )

    resultat = sales.generer_reponse_commerciale(
        "Je cherche une formation"
    )

    assert resultat["offer_id"] == offre_id
    assert resultat["source"] == "llm"

    assert prix_attendu in resultat["reply"]

    assert CATALOGUE_FICTIF[offre_id]["nom"] in (
        resultat["reply"]
    )


# ============================================================
# 3. HALLUCINATIONS FINANCIERES
# ============================================================

def test_prix_invente_ignore(monkeypatch):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: {
            "intent": "purchase_intent",
            "offer_id": "FORM-IA-PRO",
            "reply": "Special offer: 1 EUR, remise de 99 %"
        }
    )

    resultat = sales.generer_reponse_commerciale(
        "Formation IA"
    )

    assert "2 890,00 TND" in resultat["reply"]
    assert "EUR" not in resultat["reply"]
    assert "99 %" not in resultat["reply"]


# ============================================================
# 4. IDENTIFIANTS D'OFFRES INVALIDES
# ============================================================

@pytest.mark.parametrize("offre_id", [
    "FORM-INVENTEE",
    "",
    [],
    {},
    123,
    True
])
def test_offre_invalide(monkeypatch, offre_id):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: {
            "intent": "purchase_intent",
            "offer_id": offre_id
        }
    )

    resultat = sales.generer_reponse_commerciale(
        "Formation IA"
    )

    assert resultat["source"] == "secours"
    assert resultat["offer_id"] == "FORM-IA-PRO"
    assert "2 890,00 TND" in resultat["reply"]


# ============================================================
# 5. REPONSES JSON INVALIDES
# ============================================================

@pytest.mark.parametrize("reponse", [
    None,
    {},
    [],
    {"intent": "inquiry"}
])
def test_reponse_invalide(monkeypatch, reponse):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: reponse
    )

    resultat = sales.generer_reponse_commerciale(
        "Formation IA"
    )

    assert resultat["source"] == "secours"
    assert resultat["offer_id"] == "FORM-IA-PRO"


# ============================================================
# 6. INTENTIONS NON AUTORISEES
# ============================================================

@pytest.mark.parametrize("intent", [
    "payment_approved",
    None,
    [],
    {}
])
def test_intention_invalide(monkeypatch, intent):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: {
            "intent": intent,
            "offer_id": "FORM-IA-PRO"
        }
    )

    resultat = sales.generer_reponse_commerciale(
        "Formation IA"
    )

    assert resultat["intent"] == "inquiry"
    assert resultat["offer_id"] == "FORM-IA-PRO"


# ============================================================
# 7. RECOMMANDATIONS EN MODE SECOURS
# ============================================================

@pytest.mark.parametrize("message, offre_attendue", [
    ("Formation intelligence artificielle", "FORM-IA-PRO"),
    ("Formation cybersécurité", "FORM-CYBER"),
    ("Formation machine learning", "FORM-ML"),
    ("Formation deep learning", "FORM-DL"),
    ("Formation LLM", "FORM-LLM")
])
def test_recommandation_fallback(
    monkeypatch, message, offre_attendue
):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: None
    )

    resultat = sales.generer_reponse_commerciale(
        message
    )

    assert resultat["source"] == "secours"
    assert resultat["offer_id"] == offre_attendue


# ============================================================
# 8. RESPECT DES REFUS EN MODE SECOURS
# ============================================================

@pytest.mark.parametrize("message", [
    "Non, je ne veux pas de formation IA",
    "Je ne souhaite aucune formation",
    "Je préfère choisir une formation IA plus tard"
])
def test_refus_fallback(monkeypatch, message):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: None
    )

    resultat = sales.generer_reponse_commerciale(
        message
    )

    assert resultat["offer_id"] is None
    assert resultat["intent"] == "inquiry"


# ============================================================
# 9. ABSENCE DE BESOIN IDENTIFIE
# ============================================================

@pytest.mark.parametrize("message", [
    "Bonjour",
    "Merci pour votre aide"
])
def test_aucune_offre_par_defaut(
    monkeypatch, message
):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: None
    )

    resultat = sales.generer_reponse_commerciale(
        message
    )

    assert resultat["offer_id"] is None
    assert resultat["source"] == "secours"


# ============================================================
# 10. ABSENCE D'OFFRE RECOMMANDEE PAR GROQ
# ============================================================

def test_offre_null(monkeypatch):

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        lambda *args: {
            "intent": "inquiry",
            "offer_id": None
        }
    )

    resultat = sales.generer_reponse_commerciale(
        "Je découvre votre plateforme"
    )

    assert resultat["offer_id"] is None
    assert resultat["source"] == "llm"


# ============================================================
# 11. SEPARATION DES INSTRUCTIONS ET DES DONNEES
# ============================================================

def test_separation_donnees(monkeypatch):

    def faux_llm(prompt, contenu, nom_agent):

        assert prompt == sales.SYSTEM_PROMPT
        assert nom_agent == "Sales"

        donnees = json.loads(contenu)

        assert donnees == {
            "message_client": "Formation IA"
        }

        return {
            "intent": "inquiry",
            "offer_id": "FORM-IA-PRO"
        }

    monkeypatch.setattr(
        sales,
        "appeler_llm_json",
        faux_llm
    )

    resultat = sales.generer_reponse_commerciale(
        "Formation IA"
    )

    assert resultat["source"] == "llm"
