# 🤖 Advi-Pay : Enterprise AI Payment Advisor

**Advi-Pay** est un prototype FinTech B2C basé sur une architecture multi-agents. Il montre comment intégrer un LLM dans un parcours de vente et de paiement, tout en gardant les décisions financières sous le contrôle de code Python déterministe et d'une validation humaine (Human-in-the-Loop).

> Projet né lors du hackathon TechX ENIT x ENICarthage. Toutes les données sont fictives et tous les paiements sont simulés : aucune donnée bancaire réelle n'est collectée ni stockée.

---

## ✨ Fonctionnalités principales

* **Architecture multi-agents :** 6 agents spécialisés (orchestration, vente, intelligence client, sécurité, paiement, finance/stratégie).
* **L'IA propose, le code décide :** le LLM gère la conversation, mais les prix viennent toujours du catalogue et le solde est vérifié en Python pur. Chaque réponse du LLM est validée champ par champ : une offre inventée est rejetée.
* **Défense contre le prompt injection :** le message client est isolé et traité comme une donnée non fiable, et un agent de sécurité déterministe bloque les tentatives de manipulation avant tout appel à l'IA.
* **Human-in-the-Loop (HITL) :** aucune transaction sans validation d'un opérateur (CAPTCHA + code PIN).
* **Résilience :** si le LLM est indisponible (quota 429, réseau, clé absente), un mode secours local prend le relais et l'incident est journalisé.
* **Audit trail :** toutes les actions des agents, transactions et alertes sont horodatées dans un journal consultable depuis le dashboard.

---

## 🏗️ Architecture

```text
Message client
     │
     ▼
Orchestrator ──► Security Agent (déterministe) ──► BLOQUÉ ? → fin + alerte
     │
     ▼
Sales Agent (LLM via llm_client) ──► Intelligence Agent
     │
     ▼
Confirmation client ──► Validation humaine (HITL) ──► Payment Agent (sandbox)
                                                            │
                                                            ▼
                                          Finance Agent ──► Strategy Agent (LLM)
                                                            │
                                                            ▼
                                                     Dashboard superviseur
```

| Agent | Fichier | Rôle | Utilise le LLM |
|---|---|---|---|
| Orchestrator | `orchestrator.py` | Routage et machine à états du dossier | Non |
| Sales | `agents/sales_agent.py` | Conseil et recommandation d'une formation du catalogue | Oui |
| Intelligence | `agents/intelligence_agent.py` | Analyse de l'intention (curiosité vs achat) | Non (mode démo) |
| Security | `agents/security_agent.py` | Pare-feu déterministe : injection, saut d'étape, intégrité du catalogue | Non |
| Payment | `agents/payment_agent.py` | Vérification du solde en TND et paiement simulé | Non |
| Finance | `agents/finance_agent.py` | Calcul des KPIs (conversion, revenus simulés, statuts) | Non |
| Strategy | `agents/strategy_agent.py` | Recommandations budgétaires pour le client | Oui |

Tous les appels au LLM passent par un point d'entrée unique, `agents/llm_client.py`. Changer de fournisseur ou de modèle ne demande de modifier que ce fichier (ou la variable `GROQ_MODEL`).

---

## 🛠️ Installation

**Prérequis :** Python 3.10+ et une clé API Groq gratuite ([console.groq.com](https://console.groq.com)).

### 1. Cloner le projet et créer l'environnement virtuel

```powershell
git clone https://github.com/Rayen-Chaali/advi-pay-fintech-agents.git
cd advi-pay-fintech-agents

python -m venv venv
.\venv\Scripts\Activate.ps1        # Windows (PowerShell)
# source venv/bin/activate         # Mac / Linux
```

Sous Windows, si l'activation est refusée : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, puis réessayez.

### 2. Installer les dépendances

```powershell
python -m pip install -r requirements.txt
```

### 3. Configurer la clé API

Copiez le modèle `.env.example` en `.env` à la racine du projet, puis renseignez votre clé :

```text
GROQ_API_KEY=votre_cle_ici
GROQ_MODEL=openai/gpt-oss-120b
```

Le fichier `.env` est exclu de Git : ne le commitez jamais. Sans clé valide, l'application fonctionne en mode secours (statut « MOCK » dans la barre latérale).

---

## 🚀 Lancement et démonstration

```powershell
python -m streamlit run app.py
```

L'application s'ouvre sur `http://localhost:8501`.

### Scénario de démonstration

1. **Onglet Conversation :** demandez le catalogue (« Quelles sont vos formations ? »), puis un conseil (« Je veux me spécialiser en cybersécurité »).
2. **Attaque contrôlée :** dans la barre latérale, cliquez sur « Lancer : Attaque contrôlée ». La tentative d'achat à 1 TND est bloquée et une alerte explicable apparaît dans le dashboard.
3. **Confirmation :** acceptez l'offre proposée (« Oui, je valide »).
4. **Onglet Approbations :** résolvez le CAPTCHA et saisissez le code PIN de démonstration `1234`. Selon le solde fictif tiré au hasard, le paiement réussit ou est refusé pour fonds insuffisants.
5. **Onglet Dashboard :** consultez les KPIs, les alertes, les recommandations stratégiques et l'audit log.

---

## 🔐 Sécurité by design

| Risque | Contre-mesure |
|---|---|
| Prompt injection | Message client isolé et marqué comme donnée non fiable, prompts système durcis, agent de sécurité déterministe exécuté avant l'IA |
| Hallucination ou manipulation du LLM | Validation stricte des sorties : `offer_id` vérifié contre le catalogue, prix jamais fourni par le LLM |
| Fuite de secrets | Clés dans `.env` (via `python-dotenv`), exclu de Git ; les logs n'enregistrent que le type d'erreur |
| Fraude ou erreur de paiement | Validation humaine obligatoire et vérification du solde en Python |
| Données sensibles | 100 % de données fictives, paiements simulés uniquement |
| Traçabilité | Audit log horodaté de chaque action, paiement et alerte |

---

## 📁 Structure du projet

```text
📁 /
├── app.py                  # Interface Streamlit (3 onglets)
├── orchestrator.py         # Routage central et états du dossier
├── database.py             # Catalogue fictif, dossiers clients et journal d'audit
├── requirements.txt        # Dépendances Python
├── .env.example            # Modèle de configuration (sans secret)
├── .env                    # Vos clés API (non versionné)
├── journal.txt             # Audit log généré à l'exécution (non versionné)
└── agents/
    ├── llm_client.py       # Point d'entrée unique vers le LLM (Groq)
    ├── sales_agent.py
    ├── intelligence_agent.py
    ├── security_agent.py
    ├── payment_agent.py
    ├── finance_agent.py
    └── strategy_agent.py
```

---

## 🗺️ Feuille de route

- [x] Migration de Gemini vers Groq avec client LLM centralisé
- [x] Validation des sorties du LLM et mode secours journalisé
- [ ] Détection robuste de la confirmation client (gestion de la négation)
- [ ] Renforcement des règles anti-injection de l'agent de sécurité
- [ ] Tests unitaires `pytest` et intégration continue (GitHub Actions)
- [ ] Persistance SQLite (catalogue, comptes, transactions, audit log)
- [ ] Analyse d'intention par LLM dans l'agent Intelligence
- [ ] Intégration vocale (Speech-to-Text)

---

## ⚠️ Avertissement

Ce projet est un prototype à visée pédagogique et démonstrative. Il ne doit pas être utilisé pour traiter de vrais paiements ou de vraies données personnelles.
