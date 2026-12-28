"""Agent Enquêteur (LangGraph) : fausse alerte, attaque ou incertain ?

Graphe :  llm -> outils -> llm -> ... -> fin   (6 tours de LLM au maximum)
La version « sans outils » reçoit seulement le résumé de l'incident, en un seul appel : elle sert de comparaison.
"""
import json
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from isocrates.agents.llm import call_llm_turn
from isocrates.agents.masking import check_masking
from isocrates.agents.tools import TOOL_DEFINITIONS, get_incident, run_tool

MAX_TURNS = 6
FALSE_ALERT = "fausse_alerte"
ATTACK = "attaque"
UNCERTAIN = "incertain"

BASE_PROMPT = """Tu es analyste dans un centre de surveillance réseau (SOC). Un détecteur automatique a regroupé des flux suspects d'une même machine source en un incident. Tu décides s'il s'agit d'une attaque.

La plupart des incidents de ce détecteur sont de fausses alertes. Ton rôle est d'écarter celles qui sont banales, sans jamais écarter une attaque.

Cherche d'abord les signes d'attaque : balayage de ports ou de machines, série de tentatives vers un même service, saturation d'un service, connexions tenues ouvertes pour bloquer un serveur, contacts réguliers vers l'extérieur, envoi inhabituel de données, réponse anormalement grosse à une petite demande.

Décisions possibles :
- "attaque" : un de ces signes est net dans les chiffres.
- "fausse_alerte" : aucun de ces signes n'apparaît, le trafic ressemble à un usage courant, et la taille de l'incident est ordinaire. Une preuve absolue n'est pas nécessaire : un score d'anomalie au-dessus du seuil ne compte pas comme un signe, car tous les incidents en ont un.
- "incertain" : un signe existe mais il est faible, ou les faits se contredisent. L'incident ira à un analyste humain.

L'erreur la plus grave est de classer une attaque en "fausse_alerte" : personne ne la regarderait.
L'étiquette du Random Forest est un indice qui peut être faux. Elle ne suffit pas pour conclure "attaque". Mais si elle nomme une attaque, ne réponds pas "fausse_alerte" : réponds au moins "incertain".

Dans "preuves", donne 2 à 4 faits courts en français. Chaque fait contient au moins un chiffre recopié exactement comme dans les données reçues, sans calcul ni conversion.
Dans "manque", dis quelle information permettrait d'être sûr."""

TOOLS_PROMPT = """

Tu as trois outils. Utilise ceux dont tu as besoin pour vérifier tes hypothèses, puis conclus."""

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": [FALSE_ALERT, ATTACK, UNCERTAIN]},
        "confiance": {"type": "string", "enum": ["faible", "moyenne", "forte"]},
        "preuves": {"type": "array", "items": {"type": "string"}},
        "manque": {"type": "string"},
    },
    "required": ["decision", "confiance", "preuves", "manque"],
    "additionalProperties": False,
}


class State(TypedDict):
    """Ce que le graphe garde d'un tour à l'autre."""
    messages: list      # conversation envoyée au LLM
    turns: int          # nombre d'appels au LLM
    tool_calls: list    # outils appelés et leurs résultats
    data_seen: str      # tout le texte de données vu par le LLM, pour vérifier les chiffres
    answer: str         # JSON final
    stop_reason: str
    usage: dict         # tokens, coût, durée


def add_usage(usage, response):
    """Ajoute les tokens, le coût et la durée d'un appel."""
    new_usage = {}
    for key in ["input_tokens", "output_tokens", "cost", "seconds"]:
        new_usage[key] = usage.get(key, 0) + response[key]
    return new_usage


def llm_node(state):
    """Un tour de LLM. Au dernier tour, les outils sont interdits : il doit conclure."""
    turns = state["turns"] + 1
    response = call_llm_turn(BASE_PROMPT + TOOLS_PROMPT, state["messages"], DECISION_SCHEMA, TOOL_DEFINITIONS,
                             tools_allowed=turns < MAX_TURNS)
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


def tools_node(state):
    """Lance les outils demandés, vérifie le masquage, et renvoie les résultats au LLM."""
    results = []
    tool_calls = list(state["tool_calls"])
    data_seen = state["data_seen"]
    for block in state["messages"][-1]["content"]:
        if block["type"] != "tool_use":
            continue
        output = run_tool(block["name"], block["input"])
        text = json.dumps(output, ensure_ascii=False)
        check_masking(text)
        results.append({"type": "tool_result", "tool_use_id": block["id"], "content": text})
        tool_calls.append({"outil": block["name"], "arguments": block["input"], "resultat": output})
        data_seen += "\n" + text
    return {"messages": state["messages"] + [{"role": "user", "content": results}],
            "tool_calls": tool_calls, "data_seen": data_seen}


def next_step(state):
    """Continue avec les outils si le LLM en demande, sinon termine."""
    if state["stop_reason"] == "tool_use":
        return "outils"
    return END


def build_graph():
    """Construit le graphe LangGraph."""
    graph = StateGraph(State)
    graph.add_node("llm", llm_node)
    graph.add_node("outils", tools_node)
    graph.add_edge(START, "llm")
    graph.add_conditional_edges("llm", next_step, ["outils", END])
    graph.add_edge("outils", "llm")
    return graph.compile()


def extract_numbers(text):
    """Nombres d'un texte. Comprend l'écriture française : « 1 234 » et « 12,5 »."""
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", text)   # 1 234 -> 1234
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)                         # 12,5 -> 12.5
    return re.findall(r"\d+(?:\.\d+)?", text)


def unverified_numbers(evidence, data_seen):
    """Chiffres cités dans les preuves mais absents des données vues par le LLM.

    Un arrondi est accepté : 98.7 est valable si les données contiennent 98.68.
    Limite : on vérifie que le chiffre existe, pas que la phrase l'interprète bien."""
    known = []
    # Dans les données (JSON), la virgule sépare deux valeurs : on lit les nombres sans conversion
    for number in re.findall(r"\d+(?:\.\d+)?", data_seen):
        known.append(float(number))
    missing = []
    for fact in evidence:
        for number in extract_numbers(fact):
            decimals = 0
            if "." in number:
                decimals = len(number.split(".")[1])
            found = False
            for value in known:
                if round(value, decimals) == float(number):
                    found = True
                    break
            if not found:
                missing.append(number)
    return missing


def finish(incident_id, answer, stop_reason, data_seen, tool_calls, turns, usage):
    """Lit le JSON final et applique les règles de sécurité.

    Pas de réponse utilisable, ou un chiffre introuvable : la décision devient « incertain »,
    donc l'incident va à l'analyste."""
    if stop_reason == "end_turn" and answer != "":
        report = json.loads(answer)
    else:
        report = {"decision": UNCERTAIN, "confiance": "faible", "preuves": [], "manque": "Pas de réponse : " + stop_reason}
    report["incident"] = incident_id
    report["decision_du_llm"] = report["decision"]
    report["chiffres_non_verifies"] = unverified_numbers(report["preuves"], data_seen)
    if len(report["chiffres_non_verifies"]) > 0:
        report["decision"] = UNCERTAIN
    report["tours"] = turns
    report["outils"] = tool_calls
    report.update(usage)
    return report


def investigate(incident_id):
    """b) L'Enquêteur : il choisit ses outils, en 6 tours au maximum."""
    user = "Enquête sur l'incident " + incident_id + "."
    check_masking(BASE_PROMPT + TOOLS_PROMPT + user)
    state = build_graph().invoke({
        "messages": [{"role": "user", "content": user}],
        "turns": 0, "tool_calls": [], "data_seen": "", "answer": "", "stop_reason": "", "usage": {},
    })
    return finish(incident_id, state["answer"], state["stop_reason"], state["data_seen"], state["tool_calls"],
                  state["turns"], state["usage"])


def decide_without_tools(incident_id):
    """a) Un seul appel, avec le résumé de l'incident et rien d'autre."""
    summary = json.dumps(get_incident(incident_id), ensure_ascii=False)
    user = "Résumé de l'incident :\n" + summary
    check_masking(BASE_PROMPT + user)
    response = call_llm_turn(BASE_PROMPT, [{"role": "user", "content": user}], DECISION_SCHEMA)
    answer = ""
    for block in response["content"]:
        if block["type"] == "text":
            answer = block["text"]
    return finish(incident_id, answer, response["stop_reason"], summary, [], 1, add_usage({}, response))
