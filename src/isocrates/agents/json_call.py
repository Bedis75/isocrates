"""Un appel au LLM qui doit répondre par un JSON au format imposé (agents Réponse et Rapport).

Toute réponse inutilisable lève une erreur. Le graphe (soc_graph.py) l'attrape et envoie l'incident à l'analyste.
"""
import json

from isocrates.agents.llm import call_llm_turn
from isocrates.agents.masking import check_masking


class UnusableAnswer(Exception):
    """L'API a répondu, mais la réponse ne peut pas être utilisée (refus, réponse coupée, JSON illisible)."""


def ask_json(system, user, schema):
    """Envoie la demande. Renvoie (réponse sous forme de dictionnaire, coût et durée de l'appel)."""
    check_masking(system + user)   # aucune vraie IP ne doit partir vers l'API
    response = call_llm_turn(system, [{"role": "user", "content": user}], schema)
    if response["stop_reason"] != "end_turn":
        raise UnusableAnswer("réponse de l'API : " + response["stop_reason"])

    text = ""
    for block in response["content"]:
        if block["type"] == "text":
            text = block["text"]
    try:
        answer = json.loads(text)
    except json.JSONDecodeError:
        raise UnusableAnswer("JSON illisible")
    return answer, {"cost": response["cost"], "seconds": response["seconds"]}
