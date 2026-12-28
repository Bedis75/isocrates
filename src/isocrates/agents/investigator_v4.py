"""Agent Enquêteur, version 4 (dernière version) : une vraie enquête, un outil à la fois.

Différences avec la version 3 (investigator.py, gardée telle quelle pour pouvoir relire ses résultats) :
- l'agent reçoit d'abord le résumé de l'incident, et rien d'autre ;
- à chaque tour, il choisit UN seul outil, celui qui peut contredire son explication actuelle ;
- on garde le résumé de réflexion fourni par l'API à chaque tour, pour que l'analyste puisse suivre l'enquête.
  (Demander au modèle d'écrire lui-même son hypothèse à chaque tour est bloqué par l'API : « reasoning_extraction ».)
- « attaque » demande au moins deux preuves ;
- un simple manque d'historique ou de journaux ne justifie pas « incertain ».
"""
import json

from langgraph.graph import END, START, StateGraph

from isocrates.agents.investigator import (ATTACK, DECISION_SCHEMA, MAX_TURNS, UNCERTAIN, State, add_usage, finish,
                                           next_step, tools_node)
from isocrates.agents.llm import call_llm_turn
from isocrates.agents.masking import check_masking
from isocrates.agents.tools import TOOL_DEFINITIONS, get_incident

PROMPT_V4 = """Tu es enquêteur dans un centre de surveillance réseau (SOC). Un détecteur automatique a regroupé des flux suspects d'une même machine source en un incident. Tu décides s'il s'agit d'une attaque.

Méthode :
1. Tu reçois d'abord le résumé de l'incident.
2. Tu utilises un seul outil à la fois : celui dont le résultat peut contredire l'explication la plus probable.
3. Tu conclus dès que tu as assez de preuves. N'appelle pas un outil dont le résultat ne changerait pas ta décision.

La plupart des incidents de ce détecteur sont de fausses alertes. Leurs flux ont été choisis parce qu'ils étaient inhabituels : une valeur rare ou un score au-dessus du seuil n'est donc pas un signe d'attaque.

Signes précis d'attaque : balayage de ports ou de machines, série de tentatives vers un même service, saturation d'un service, connexions tenues ouvertes en grand nombre pour bloquer un serveur, contacts réguliers vers une même machine extérieure, envoi de données très supérieur à la normale vers l'extérieur, réponse énorme d'un serveur interne à une petite demande.

Décisions :
- "fausse_alerte" : une explication normale est cohérente avec les faits (navigation web, téléchargement, mise à jour, service interne...) et aucun signe précis d'attaque n'est présent. L'historique et les journaux manquent toujours : leur absence ne suffit pas pour répondre "incertain".
- "incertain" : un signe précis d'attaque est présent et reste inexpliqué. L'incident ira à un analyste humain.
- "attaque" : au moins deux preuves indépendantes montrent un signe précis d'attaque. Deux mesures du même fait ne comptent que pour une preuve.

L'erreur la plus grave est de classer une attaque en "fausse_alerte" : personne ne la regarderait.
L'étiquette du Random Forest est un indice qui peut être faux : elle ne compte pas comme une preuve. Mais si elle nomme une attaque, réponds au moins "incertain".

Dans "preuves", donne 2 à 4 faits courts en français, chacun avec au moins un chiffre recopié exactement comme dans les données reçues. N'additionne pas, ne convertis pas et n'arrondis pas les chiffres.
Dans "manque", dis quelle information permettrait d'être sûr."""


def tools_without_summary():
    """compare_to_normal et get_flows. get_incident n'est plus proposé : son résultat est donné au départ."""
    definitions = []
    for definition in TOOL_DEFINITIONS:
        if definition["name"] != "get_incident":
            definitions.append(definition)
    return definitions


TOOLS_V4 = tools_without_summary()


def thinking_summaries(messages):
    """Résumé de réflexion de chaque tour du LLM (texte vide si l'API n'en donne pas)."""
    summaries = []
    for message in messages:
        if message["role"] != "assistant":
            continue
        text = ""
        for block in message["content"]:
            if block["type"] == "thinking":
                text += block.get("thinking", "")
        summaries.append(text.strip())
    return summaries


def llm_node_v4(state):
    """Un tour de LLM : un seul outil, ou la conclusion. Au dernier tour, il doit conclure."""
    turns = state["turns"] + 1
    response = call_llm_turn(PROMPT_V4, state["messages"], DECISION_SCHEMA, TOOLS_V4,
                             tools_allowed=turns < MAX_TURNS, one_tool=True, show_summary=True)
    answer = ""
    if response["stop_reason"] == "end_turn":
        for block in response["content"]:
            if block["type"] == "text":
                answer = block["text"]
    return {
        "messages": state["messages"] + [{"role": "assistant", "content": response["content"]}],
        "turns": turns,
        "answer": answer,
        "stop_reason": response["stop_reason"],
        "usage": add_usage(state["usage"], response),
    }


def build_graph_v4():
    """Même graphe que la version 3 : llm -> outils -> llm -> ... -> fin."""
    graph = StateGraph(State)
    graph.add_node("llm", llm_node_v4)
    graph.add_node("outils", tools_node)
    graph.add_edge(START, "llm")
    graph.add_conditional_edges("llm", next_step, ["outils", END])
    graph.add_edge("outils", "llm")
    return graph.compile()


def investigate_v4(incident_id):
    """Enquête complète sur un incident."""
    summary = get_incident(incident_id)
    summary_text = json.dumps(summary, ensure_ascii=False)
    user = "Résumé de l'incident :\n" + summary_text
    check_masking(PROMPT_V4 + user)
    state = build_graph_v4().invoke({
        "messages": [{"role": "user", "content": user}],
        "turns": 0, "tool_calls": [], "data_seen": summary_text, "answer": "", "stop_reason": "", "usage": {},
    })
    report = finish(incident_id, state["answer"], state["stop_reason"], state["data_seen"], state["tool_calls"],
                    state["turns"], state["usage"])
    # Règle de Bedis : « attaque » demande au moins deux preuves
    if report["decision"] == ATTACK and len(report["preuves"]) < 2:
        report["decision"] = UNCERTAIN
    report["resume"] = summary
    report["reflexions"] = thinking_summaries(state["messages"])
    return report
