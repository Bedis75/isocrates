"""Le graphe complet : Enquêteur -> ATT&CK -> Réponse -> Rapport, puis attente de la validation humaine.

- « fausse_alerte » : l'Enquêteur passe directement au Rapport (rapport court).
- Panne ou refus de l'API : l'incident continue, avec la raison, et il est à lire par l'analyste.

L'agent Réponse existe en deux versions : v1 (notebook 07e, par défaut) et v2 (notebook 07f).

Il faut charger les données avant (tools.load_data).
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from isocrates.agents.attack_agent import find_technique
from isocrates.agents.attack_choice import UNCERTAIN
from isocrates.agents.investigator import FALSE_ALERT
from isocrates.agents.investigator_v4 import investigate_v4
from isocrates.agents.report_agent import build_report, restore_ips, summary_without_llm, write_summary
from isocrates.agents.response_agent import default_checks, propose_actions
from isocrates.agents.response_agent_v2 import add_rf_check, propose_actions_v2
from isocrates.agents.tools import get_incident

UNKNOWN_TECHNIQUE = {"id": None, "nom": UNCERTAIN}


class SocState(TypedDict):
    """Ce que les agents se transmettent."""
    incident_id: str
    version_reponse: str   # « v1 » ou « v2 » : version de l'agent Réponse
    enquete: dict       # résultat de l'Enquêteur v4
    technique: dict     # technique ATT&CK, ou None pour une fausse alerte
    reponse: dict       # actions proposées
    rapport: object     # rapport final masqué (Pydantic)
    avertissements: list
    pannes: list
    trace: dict         # ce que chaque agent a produit


def failure_text(agent, error):
    """Raison lisible d'une panne."""
    return agent + " : " + type(error).__name__ + " : " + str(error)


def empty_investigation(incident_id, reason):
    """Enquête de remplacement quand l'Enquêteur n'a pas pu répondre. Le résumé vient du code."""
    return {"incident": incident_id, "decision": UNCERTAIN, "confiance": "faible", "preuves": [],
            "manque": "Enquête non faite : " + reason, "chiffres_non_verifies": [], "outils": [],
            "resume": get_incident(incident_id), "cost": 0.0, "seconds": 0.0}


# Dans chaque agent, « except Exception » est voulu : quelle que soit l'erreur, l'incident doit
# arriver à l'analyste. La raison est toujours gardée dans « pannes ».

def investigator_node(state):
    """Agent 1 : l'Enquêteur v4, sans aucun changement."""
    failures = list(state["pannes"])
    warnings = list(state["avertissements"])
    try:
        investigation = investigate_v4(state["incident_id"])
        if investigation["manque"].startswith("Pas de réponse"):   # refus de l'API, déjà classé « incertain » par v4
            failures.append("Enquêteur : " + investigation["manque"])
    except Exception as error:
        failures.append(failure_text("Enquêteur", error))
        investigation = empty_investigation(state["incident_id"], type(error).__name__)
    if len(investigation["chiffres_non_verifies"]) > 0:
        warnings.append("Chiffre non vérifié dans les preuves : " + ", ".join(investigation["chiffres_non_verifies"]))
    return {"enquete": investigation, "pannes": failures, "avertissements": warnings,
            "trace": {**state["trace"], "enqueteur": investigation}}


def after_investigator(state):
    """Fausse alerte, ou enquête en panne : directement au Rapport. Sinon : agent ATT&CK."""
    if state["enquete"]["decision"] == FALSE_ALERT or len(state["pannes"]) > 0:
        return "rapport"
    return "attack"


def attack_node(state):
    """Agent 2 : la technique ATT&CK. En cas de panne, elle devient « incertain »."""
    failures = list(state["pannes"])
    warnings = list(state["avertissements"])
    try:
        result = find_technique(state["enquete"])
        if result["avertissement"] != "":
            warnings.append(result["avertissement"])
    except Exception as error:
        failures.append(failure_text("ATT&CK", error))
        result = {"technique": UNKNOWN_TECHNIQUE, "cost": 0.0, "seconds": 0.0}
    return {"technique": result["technique"], "pannes": failures, "avertissements": warnings,
            "trace": {**state["trace"], "attack": result}}


def response_node(state):
    """Agent 3 : les actions proposées. En cas de panne, des vérifications générales."""
    failures = list(state["pannes"])
    warnings = list(state["avertissements"])
    try:
        if state["version_reponse"] == "v2":
            result = propose_actions_v2(state["enquete"], state["technique"])
        else:
            result = propose_actions(state["enquete"], state["technique"])
        warnings.extend(result["avertissements"])
    except Exception as error:
        failures.append(failure_text("Réponse", error))
        result = {"actions": default_checks(), "note_d3fend": "", "ids_hors_liste": [], "cost": 0.0, "seconds": 0.0}
    if state["version_reponse"] == "v2":   # hors du « try » : la piste du RF est donnée même en cas de panne
        result["actions"] = add_rf_check(result["actions"], state["enquete"])
    return {"reponse": result, "pannes": failures, "avertissements": warnings,
            "trace": {**state["trace"], "reponse": result}}


def report_node(state):
    """Agent 4 : le rapport. En cas de panne, le résumé est écrit par le code."""
    failures = list(state["pannes"])
    warnings = list(state["avertissements"])
    investigation = state["enquete"]
    technique = state["technique"]
    response = state["reponse"]
    if len(response) == 0:   # les agents 2 et 3 n'ont pas été appelés
        response = {"actions": [], "note_d3fend": ""}
        if investigation["decision"] != FALSE_ALERT:   # enquête en panne
            technique = UNKNOWN_TECHNIQUE
            response["actions"] = default_checks()
            if state["version_reponse"] == "v2":
                response["actions"] = add_rf_check(response["actions"], investigation)

    usage = {"cost": 0.0, "seconds": 0.0}
    try:
        summary, missing, usage = write_summary(investigation, technique, response)
        if len(missing) > 0:
            warnings.append("Chiffre non vérifié dans le résumé : " + ", ".join(missing))
    except Exception as error:
        failures.append(failure_text("Rapport", error))
        summary = summary_without_llm(investigation)
    report = build_report(investigation, technique, response, summary, warnings, failures)
    return {"rapport": report, "pannes": failures, "avertissements": warnings,
            "trace": {**state["trace"], "rapport": usage}}


def build_soc_graph():
    """Construit le graphe LangGraph."""
    graph = StateGraph(SocState)
    # « _node » : LangGraph interdit de donner à un agent le nom d'un champ de l'état (reponse, rapport)
    graph.add_node("enqueteur", investigator_node)
    graph.add_node("attack", attack_node)
    graph.add_node("reponse_node", response_node)
    graph.add_node("rapport_node", report_node)
    graph.add_edge(START, "enqueteur")
    graph.add_conditional_edges("enqueteur", after_investigator, {"attack": "attack", "rapport": "rapport_node"})
    graph.add_edge("attack", "reponse_node")
    graph.add_edge("reponse_node", "rapport_node")
    graph.add_edge("rapport_node", END)
    return graph.compile()


def run_soc(incident_id, response_version="v1"):
    """Traite un incident. Le résultat attend la validation humaine : rien n'est exécuté.

    response_version : « v1 » (par défaut, comme dans le notebook 07e) ou « v2 » (corrections de l'étape 21).

    Renvoie : rapport (vraies IP, pour l'analyste), rapport_masque (sans IP) et trace (travail de chaque agent)."""
    if response_version not in ["v1", "v2"]:
        raise ValueError("version de l'agent Réponse inconnue : " + str(response_version))
    state = build_soc_graph().invoke({
        "incident_id": incident_id, "version_reponse": response_version, "enquete": {}, "technique": None,
        "reponse": {}, "rapport": None, "avertissements": [], "pannes": [], "trace": {},
    })
    masked_report = state["rapport"]
    return {"rapport": restore_ips(masked_report, incident_id), "rapport_masque": masked_report, "trace": state["trace"]}
