"""Agent Réponse : quelles actions proposer à l'analyste ?

- Technique connue : le CODE prend la liste officielle (mitigations ATT&CK et défenses D3FEND liées).
  Le LLM choisit au maximum 3 actions dans cette liste, puis le code vérifie chaque identifiant.
- Technique « incertain » : le LLM propose seulement des vérifications à faire, sans identifiant.

Chaque action a le statut « proposée ». Aucune action n'est exécutée : ce fichier n'agit sur aucune machine.
"""
import json
import re

from isocrates.agents.attack_agent import incident_facts
from isocrates.agents.investigator import unverified_numbers
from isocrates.agents.json_call import ask_json
from isocrates.rag.retriever import get_by_id

MAX_ACTIONS = 3
MAX_WORDS = 40        # longueur de la description de chaque action dans la liste
PROPOSED = "proposée"
MITIGATION_TYPE = "mitigation ATT&CK"
DEFENSE_TYPE = "défense D3FEND"
CHECK_TYPE = "vérification"

ACTIONS_PROMPT = """Tu aides un analyste d'un centre de surveillance réseau (SOC). On te donne un incident, la technique ATT&CK probable et une liste d'actions officielles.

Choisis de 1 à 3 actions de la liste, les plus utiles pour CET incident : elles doivent correspondre au service visé et à ce que montrent les faits. Moins de 3 si les autres n'aident pas.

Pour chaque action :
- "id" : l'identifiant recopié exactement depuis la liste ;
- "explication" : une seule phrase simple en français, qui dit quoi faire et pourquoi dans cet incident.

Ce sont des propositions : un humain décide. N'écris jamais qu'une action a été faite. Si tu cites un chiffre, recopie-le exactement."""

CHECKS_PROMPT = """Tu aides un analyste d'un centre de surveillance réseau (SOC). On te donne un incident dont la technique d'attaque est incertaine : c'est peut-être une fausse alerte.

Propose de 1 à 3 vérifications que l'analyste peut faire pour trancher (journaux à lire, machine ou service à identifier, question à poser). Ne propose ni blocage ni changement de configuration. Ne cite aucun identifiant ATT&CK ou D3FEND.

Chaque vérification est une seule phrase simple en français, adaptée à cet incident. Si tu cites un chiffre, recopie-le exactement."""

ACTIONS_SCHEMA = {
    "type": "object",
    "properties": {
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "explication": {"type": "string"}},
                "required": ["id", "explication"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["actions"],
    "additionalProperties": False,
}
CHECKS_SCHEMA = {
    "type": "object",
    "properties": {"verifications": {"type": "array", "items": {"type": "string"}}},
    "required": ["verifications"],
    "additionalProperties": False,
}


def make_action(action_type, action_id, name, explanation):
    """Une action proposée. Le statut est toujours le même : seul l'analyste pourra le changer."""
    return {"type": action_type, "id": action_id, "nom": name, "explication": explanation, "statut": PROPOSED}


def default_checks():
    """Vérifications écrites à l'avance, utilisées quand le LLM n'a rien donné d'utilisable."""
    return [
        make_action(CHECK_TYPE, None, "Vérification", "Identifier la machine source et la personne ou le service qui l'utilise."),
        make_action(CHECK_TYPE, None, "Vérification", "Lire les journaux des machines contactées pendant la durée de l'incident."),
    ]


def official_actions(technique_id):
    """Liste officielle pour une technique : {identifiant: type, nom, description}. Aucun LLM ici."""
    fiche = get_by_id(technique_id)
    actions = {}
    for mitigation in fiche["mitigations"]:
        actions[mitigation["doc_id"]] = {"type": MITIGATION_TYPE, "nom": mitigation["name"], "description": mitigation["how"]}
    for defense in fiche.get("d3fend", []):
        defense_fiche = get_by_id(defense["doc_id"])   # None si D3FEND ne donne pas de définition
        description = ""
        if defense_fiche is not None:
            description = defense_fiche["text"]
        actions[defense["doc_id"]] = {"type": DEFENSE_TYPE, "nom": defense["name"], "description": description}
    return actions


def d3fend_note(technique_id):
    """Dit clairement si D3FEND ne propose rien pour cette technique (cas de T1046)."""
    if technique_id is None:
        return ""
    if len(get_by_id(technique_id).get("d3fend", [])) == 0:
        return "D3FEND ne donne aucune défense officielle pour " + technique_id + ". Seules les mitigations ATT&CK sont proposées."
    return ""


def keep_official(chosen, official):
    """Garde les actions du LLM dont l'identifiant est dans la liste officielle, 3 au maximum.

    Renvoie (actions gardées, identifiants hors liste). Le nom vient de la liste, pas du LLM."""
    kept = []
    kept_ids = []
    rejected = []
    for item in chosen:
        action_id = item["id"]
        if action_id not in official:
            rejected.append(action_id)
        elif action_id not in kept_ids and len(kept) < MAX_ACTIONS:
            kept_ids.append(action_id)
            kept.append(make_action(official[action_id]["type"], action_id, official[action_id]["nom"], item["explication"]))
    return kept, rejected


def choose_actions(investigation, technique):
    """Technique connue : le LLM choisit dans la liste officielle."""
    official = official_actions(technique["id"])
    warnings = []
    if len(official) == 0:
        warnings.append("Aucune action officielle pour " + technique["id"] + " : vérifications générales proposées.")
        return {"actions": default_checks(), "ids_hors_liste": [], "avertissements": warnings, "cost": 0.0, "seconds": 0.0}

    lines = []
    for action_id, action in official.items():
        words = action["description"].split()
        lines.append(action_id + " - " + action["nom"] + " (" + action["type"] + "). " + " ".join(words[:MAX_WORDS]))
    user = ("Incident :\n" + incident_facts(investigation)
            + "\n\nTechnique probable : " + technique["id"] + " " + technique["nom"]
            + "\n\nListe des actions officielles :\n" + "\n".join(lines))
    answer, usage = ask_json(ACTIONS_PROMPT, user, ACTIONS_SCHEMA)

    actions, rejected = keep_official(answer["actions"], official)
    for action_id in rejected:
        warnings.append("ID d'action hors de la liste officielle, retiré : " + action_id)
    if len(actions) == 0:
        actions = default_checks()
        warnings.append("Aucune action valable choisie par le LLM : vérifications générales proposées.")
    return {"actions": actions, "ids_hors_liste": rejected, "avertissements": warnings, **usage}


def choose_checks(investigation):
    """Technique incertaine : seulement des vérifications, sans identifiant."""
    user = "Incident :\n" + incident_facts(investigation) + "\n\nCe qui manque selon l'Enquêteur : " + investigation["manque"]
    answer, usage = ask_json(CHECKS_PROMPT, user, CHECKS_SCHEMA)

    actions = []
    rejected = []
    warnings = []
    for sentence in answer["verifications"][:MAX_ACTIONS]:
        # Un identifiant ATT&CK ou D3FEND n'a rien à faire ici : la technique n'est pas connue
        found = re.findall(r"\b(?:T\d{4}(?:\.\d{3})?|M\d{4}|D3-[A-Z]+)\b", sentence)
        if len(found) > 0:
            rejected.extend(found)
            warnings.append("Vérification retirée, car elle cite un ID : " + ", ".join(found))
        else:
            actions.append(make_action(CHECK_TYPE, None, "Vérification", sentence))
    if len(actions) == 0:
        actions = default_checks()
        warnings.append("Aucune vérification valable donnée par le LLM : vérifications générales proposées.")
    return {"actions": actions, "ids_hors_liste": rejected, "avertissements": warnings, **usage}


def propose_actions(investigation, technique):
    """Point d'entrée de l'agent Réponse."""
    if technique["id"] is None:
        result = choose_checks(investigation)
    else:
        result = choose_actions(investigation, technique)

    # Les phrases viennent du LLM : leurs chiffres sont contrôlés comme ceux de l'Enquêteur
    known = json.dumps([investigation["resume"], investigation["outils"], technique, list(official_ids(technique))],
                       ensure_ascii=False)
    for action in result["actions"]:
        missing = unverified_numbers([action["explication"]], known)
        if len(missing) > 0:
            result["avertissements"].append("Chiffre non vérifié dans une action : " + ", ".join(missing))
    result["note_d3fend"] = d3fend_note(technique["id"])
    return result


def official_ids(technique):
    """Identifiants que le LLM a le droit de citer (aucun si la technique est incertaine)."""
    if technique["id"] is None:
        return []
    return official_actions(technique["id"]).keys()
