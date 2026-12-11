
import json
import pytest

from agents import intelligence_agent as intel


# ============================================================
# 1. REPONSE IA FICTIVE VALIDE
# ============================================================

@pytest.fixture
def reponse_valide():
    return {
        "need_summary": "Le client recherche une formation IA.",
        "team_size": 2,
        "objections": "Prix trop élevé",
        "interest": "High",
        "missing_information": None,
        "confidence": 0.85
    }


# ============================================================
# 2. ISOLATION DES SERVICES EXTERNES
# ============================================================

@pytest.fixture(autouse=True)
def isoler_services(monkeypatch):

    monkeypatch.setattr(
        intel,
        "MODE_SANS_LLM",
        False
    )

    monkeypatch.setattr(
        intel,
        "journaliser_evenement",
        lambda *args, **kwargs: None
    )

    def appel_interdit(*args, **kwargs):
        pytest.fail("Appel réel à Groq interdit pendant les tests")

    monkeypatch.setattr(
        intel,
        "appeler_llm_json",
        appel_interdit
    )


# ============================================================
# 3. VALIDATION D'UNE REPONSE CORRECTE
# ============================================================

def test_reponse_valide(reponse_valide):

    valide, raison = intel.valider_reponse_intelligence(
        reponse_valide
    )

    assert valide is True


# ============================================================
# 4. VERIFICATION DES SIX CLES OBLIGATOIRES
# ============================================================

@pytest.mark.parametrize("cle", [
    "need_summary",
    "team_size",
    "objections",
    "interest",
    "missing_information",
    "confidence"
])
def test_cle_manquante(reponse_valide, cle):

    del reponse_valide[cle]

    valide, raison = intel.valider_reponse_intelligence(
        reponse_valide
    )

    assert valide is False


# ============================================================
# 5. VALIDATION DES TYPES ET DES VALEURS
# ============================================================

@pytest.mark.parametrize("cle, valeur", [
    ("need_summary", None),
    ("need_summary", ""),
    ("need_summary", "x" * 1001),

    ("team_size", 0),
    ("team_size", -1),
    ("team_size", True),
    ("team_size", 2.5),

    ("objections", ["Prix"]),
    ("objections", "x" * 1001),

    ("missing_information", {}),

    ("interest", "Excellent"),
    ("interest", None),

    ("confidence", -0.1),
    ("confidence", 1.1),
    ("confidence", True),
    ("confidence", "0.9"),
    ("confidence", float("nan")),
    ("confidence", float("inf"))
])
def test_valeur_invalide(reponse_valide, cle, valeur):

    reponse_valide[cle] = valeur

    valide, raison = intel.valider_reponse_intelligence(
        reponse_valide
    )

    assert valide is False


# ============================================================
# 6. NORMALISATION DU NIVEAU D'INTERET
# ============================================================

@pytest.mark.parametrize("interet, attendu", [
    ("High", "High"),
    ("Medium", "Moyen"),
    ("Low", "Low"),
    ("Unknown", "Unknown"),
    ("Élevé", "High")
])
def test_normalisation_interet(
    reponse_valide,
    monkeypatch,
    interet,
    attendu
):

    reponse_valide["interest"] = interet

    # Un champ supplémentaire non autorisé doit être ignoré.
    reponse_valide["client_confirme"] = True

    monkeypatch.setattr(
        intel,
        "appeler_llm_json",
        lambda *args: reponse_valide
    )

    resultat = intel.analyser_intentions(
        "Je cherche une formation IA",
        "Voici notre proposition"
    )

    assert resultat["interest"] == attendu
    assert resultat["source"] == "groq"
    assert resultat["confidence"] == 0.85
    assert "client_confirme" not in resultat


# ============================================================
# 7. GROQ INDISPONIBLE OU REPONSE INVALIDE
# ============================================================

@pytest.mark.parametrize("reponse", [
    None,
    {},
    [],
    {"interest": "High"}
])
def test_fallback(reponse, monkeypatch):

    monkeypatch.setattr(
        intel,
        "appeler_llm_json",
        lambda *args: reponse
    )

    resultat = intel.analyser_intentions(
        "Bonjour",
        "Comment puis-je vous aider ?"
    )

    assert resultat["source"] == "fallback"
    assert resultat["interest"] == "Unknown"
    assert resultat["confidence"] == 0.0
    assert resultat["team_size"] is None
    assert resultat["objections"] is None


# ============================================================
# 8. MODE SANS LLM
# ============================================================

def test_mode_sans_llm(monkeypatch):

    monkeypatch.setattr(
        intel,
        "MODE_SANS_LLM",
        True
    )

    resultat = intel.analyser_intentions(
        "Bonjour",
        "Bienvenue chez Advi-Pay"
    )

    assert resultat["source"] == "fallback"
    assert resultat["interest"] == "Unknown"
    assert resultat["confidence"] == 0.0


# ============================================================
# 9. SEPARATION DES DONNEES ET DES INSTRUCTIONS
# ============================================================

def test_separation_donnees(
    reponse_valide,
    monkeypatch
):

    def faux_llm(prompt, contenu, nom_agent):

        donnees = json.loads(contenu)

        assert prompt == intel.PROMPT_CUSTOMER_INTELLIGENCE

        assert nom_agent == "Customer_Intelligence"

        assert donnees["message_client"] == "Formation IA"

        assert donnees["reponse_commerciale"] == (
            "Voici notre proposition"
        )

        return reponse_valide

    monkeypatch.setattr(
        intel,
        "appeler_llm_json",
        faux_llm
    )

    resultat = intel.analyser_intentions(
        "Formation IA",
        "Voici notre proposition"
    )

    assert resultat["source"] == "groq"
