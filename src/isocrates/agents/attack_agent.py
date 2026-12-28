"""Agent ATT&CK : quelle technique MITRE explique le mieux l'incident ?

Il utilise la méthode C, retenue dans le notebook 07, sans changer ses consignes.
Il peut répondre « incertain ». Son identifiant est vérifié dans la base ATT&CK.
"""
import json

from isocrates.agents.attack_choice import UNCERTAIN, method_c
from isocrates.agents.json_call import UnusableAnswer
from isocrates.agents.masking import check_masking
from isocrates.rag.config import TECHNIQUE
from isocrates.rag.retriever import get_by_id


def incident_facts(investigation):
    """Texte donné à l'agent : le résumé masqué de l'incident et les preuves de l'Enquêteur.

    Le résumé contient l'étiquette du RF, déjà présentée comme un indice non vérifié.
    La décision de l'Enquêteur n'est pas donnée : l'agent doit juger les faits lui-même."""
    text = json.dumps(investigation["resume"], ensure_ascii=False)
    text += "\n\nFacts noted by the investigator:"
    for fact in investigation["preuves"]:
        text += "\n- " + fact
    return text


def check_technique(answer):
    """Vérifie l'identifiant donné par le LLM. Renvoie (technique, avertissement).

    Un identifiant absent de la base (inventé, ou celui d'une mitigation) devient « incertain »."""
    if answer == UNCERTAIN:
        return {"id": None, "nom": UNCERTAIN}, ""
    fiche = get_by_id(answer)
    if fiche is None or fiche["type"] != TECHNIQUE:
        return {"id": None, "nom": UNCERTAIN}, "ID de technique inventé par le LLM, retiré : " + answer
    return {"id": answer, "nom": fiche["name"]}, ""


def find_technique(investigation):
    """Lance la méthode C sur un incident."""
    question = incident_facts(investigation)
    check_masking(question)
    result = method_c(question)
    if result["stop_reason"] != "end_turn" or result["answer"] == "":
        raise UnusableAnswer("réponse de l'API : " + result["stop_reason"])

    technique, warning = check_technique(result["answer"])
    return {
        "technique": technique,
        "avertissement": warning,
        "reponse_du_llm": result["answer"],
        "recherche": result["query"],
        "fiches_donnees": result["fiches"],
        "dans_les_fiches": result["answer"] in result["fiches"],
        "cost": result["cost"],
        "seconds": result["seconds"],
    }
