"""Deterministic catalog and offline simulation helpers."""

import logging
import random
import uuid
from datetime import datetime

CATALOG = {
    "FORM-IA-PRO": {"name": "Agentic AI Bootcamp", "price": 2890.0},
    "FORM-CYBER": {"name": "Cybersecurity & Defense", "price": 3200.0},
    "FORM-ML": {"name": "Advanced Machine Learning", "price": 2950.0},
    "FORM-DL": {"name": "Deep Learning & Vision", "price": 3100.0},
    "FORM-LLM": {"name": "Mastering LLMs", "price": 2500.0},
}


def new_dossier(session_id):
    return {
        "client_id": f"CL-{uuid.uuid4().hex[:8].upper()}",
        "session": session_id,
        "created_at": datetime.now().isoformat(),
        "dossier_status": "NEW",
        "client_balance": random.choice([2000.0, 3500.0, 5000.0]),
        "agent_results": {},
        "alerts": [],
    }


def log_event(event_type: str, details: str = "") -> None:
    """Only internal event codes may enter diagnostic logs."""
    logging.getLogger("advi_pay").info("%s", event_type)
