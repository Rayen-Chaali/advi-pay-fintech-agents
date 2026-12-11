# agents/llm_client.py
"""
Point d'entrée UNIQUE vers le LLM (Groq).
Aucun autre fichier du projet n'importe directement le SDK du fournisseur.

Sécurité :
- La clé API est lue depuis l'environnement (.env), jamais écrite dans le code.
- Le message client est envoyé dans le rôle "user", séparé des règles "system".
- Les erreurs sont journalisées par TYPE uniquement (pas de contenu sensible dans les logs).
- Toute erreur renvoie None : l'agent appelant bascule alors sur son mode de secours.
"""
import json
import os
import re

from database import journaliser_evenement

MODELE_PAR_DEFAUT = "openai/gpt-oss-120b"

_client = None


def llm_disponible():
    return bool(os.getenv("GROQ_API_KEY"))


def nom_modele():
    return os.getenv("GROQ_MODEL", MODELE_PAR_DEFAUT)


def _get_client():
    """Crée le client une seule fois (import paresseux : l'app démarre même sans la librairie)."""
    global _client
    if _client is None:
        if not llm_disponible():
            return None
        from groq import Groq
        _client = Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=20.0, max_retries=1)
    return _client


def _extraire_json(texte):
    """Extrait le premier objet JSON, même si le modèle l'entoure de Markdown."""
    match = re.search(r"\{.*\}", texte or "", re.DOTALL)
    if not match:
        raise ValueError("Aucun objet JSON dans la réponse")
    return json.loads(match.group(0))


def appeler_llm_json(system_prompt, contenu_utilisateur, nom_agent):
    """
    Envoie une requête au LLM et renvoie un dict, ou None en cas d'échec.
    Le system_prompt DOIT contenir le mot "JSON" (exigence du mode JSON de Groq).
    """
    try:
        client = _get_client()
        if client is None:
            journaliser_evenement("LLM_INDISPONIBLE", f"{nom_agent} : GROQ_API_KEY absente, mode secours.")
            return None

        reponse = client.chat.completions.create(
            model=nom_modele(),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": contenu_utilisateur},
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=2000,
        )
        return _extraire_json(reponse.choices[0].message.content)

    except Exception as e:
        # On journalise le type d'erreur (RateLimitError, APIConnectionError...), pas le contenu.
        journaliser_evenement("ERREUR_LLM", f"{nom_agent} : {type(e).__name__}, bascule sur le mode secours.")
        print(f"❌ {nom_agent} - erreur LLM : {type(e).__name__}: {e}")
        return None
