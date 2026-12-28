"""Agent Réponse, version 2 : trois règles ajoutées dans le code (étape 21).

La version 1 (response_agent.py) est gardée telle quelle : le notebook 07e l'a mesurée.

A. Enquêteur « incertain » : seulement des vérifications et des actions d'observation.
B. Enquêteur « attaque », technique connue : au moins une action qui freine, si la liste officielle en a une.
C. Le RF nomme une attaque : une vérification écrite à l'avance teste cette attaque précise.

Le LLM propose, puis le code retire ou ajoute. Aucune action n'est exécutée.
"""
import json
import re

from isocrates.agents.attack_agent import incident_facts
from isocrates.agents.investigator import ATTACK, unverified_numbers
from isocrates.agents.json_call import ask_json
from isocrates.agents.response_agent import (ACTIONS_PROMPT, ACTIONS_SCHEMA, CHECK_TYPE, MAX_ACTIONS, MAX_WORDS,
                                             choose_checks, default_checks, keep_official, make_action,
                                             official_actions, official_ids)
from isocrates.rag.retriever import get_by_id

# ---------- Règle A : ce qui observe ----------
OBSERVE_TACTIC = "Detect"   # la tactique D3FEND des défenses qui regardent sans rien changer

# Verbes d'action interdits quand on ne fait qu'observer. Un ID permis ne suffit pas : le LLM pourrait
# écrire « bloquer machine_A » dans la phrase. C'est volontairement strict : « filtrer les journaux » est refusé aussi.
FORBIDDEN_VERBS = ["bloquer", "filtrer", "isoler", "couper", "fermer", "arrêter", "limiter", "restreindre", "interdire",
                   "empêcher", "désactiver", "activer", "déconnecter", "verrouiller", "configurer", "reconfigurer",
                   "modifier", "changer", "installer", "supprimer", "redémarrer", "réinitialiser", "renforcer",
                   "mettre en place", "mettre à jour", "mettre en quarantaine"]

# Les mêmes demandes, écrites autrement (étape 22). Seulement des mots entiers :
# - « filtrage » est refusé, mais « exfiltration » est accepté ;
# - « on isole » est refusé, mais « échecs isolés » est accepté : ici « isolés » décrit, il ne demande rien.
# Le mot « filtre » seul est accepté, car c'est aussi un nom (« lire le filtre du pare-feu »).
FORBIDDEN_FORMS = ["blocage", "blocages", "bloque", "bloquent", "bloquons", "bloquez", "bloquera", "bloquant",
                   "filtrage", "filtrages", "on filtre", "filtrons", "filtrez", "filtrera", "filtrant",
                   "isolement", "isole", "isolent", "isolons", "isolez", "isolera", "isolant",
                   "quarantaine",
                   "doit être bloqué", "doit être bloquée", "doit être filtré", "doit être filtrée",
                   "doit être isolé", "doit être isolée"]

# ---------- Règle B : ce qui freine ----------
# « Freine » = agit tout de suite sur l'attaque en cours : moins de trafic, moins de tentatives, ou accès coupé.
# D3FEND : Isolate (filtrer, séparer) et Evict (couper un accès, arrêter un programme).
# Pas Harden (mots de passe plus forts, mises à jour) : utile, mais pour la prochaine attaque.
BRAKING_TACTICS = ["Isolate", "Evict"]

# ATT&CK ne donne pas de tactique aux mitigations : la liste est donc écrite à la main.
# L'ordre compte : si le LLM n'en choisit aucune, le code prend la première qui est dans la liste officielle.
# Absentes exprès : M1032 (double authentification), M1027 (mots de passe), M1051 (mises à jour)...
# Elles rendent l'attaque moins utile, mais ne la ralentissent pas pendant qu'elle a lieu.
BRAKING_MITIGATIONS = {
    "M1037": "Filtrer ou limiter le trafic de machine_A vers le service visé.",
    "M1036": "Verrouiller un compte après plusieurs échecs de connexion, pour ralentir les tentatives.",
    "M1031": "Utiliser le système de prévention d'intrusion pour bloquer ce trafic.",
    "M1035": "Limiter l'accès au service visé aux seules machines qui en ont besoin.",
    "M1030": "Séparer machine_A du service visé par une règle entre les zones du réseau.",
    "M1042": "Désactiver le service visé s'il n'est pas nécessaire.",
}

# ---------- Règle C : une vérification par attaque connue du RF ----------
RF_CHECK_NAME = "Vérification (piste du RF, non confirmée)"
# Aucun chiffre dans ces phrases : elles sont écrites à l'avance, donc valables pour tout incident.
RF_CHECKS = {
    "ftp_patator": "compter, dans les journaux du serveur FTP visé, les échecs de connexion venant de machine_A, "
                   "et chercher une connexion réussie après une série d'échecs.",
    "ssh_patator": "compter, dans les journaux d'authentification SSH du serveur visé, les échecs venant de machine_A, "
                   "et chercher une connexion réussie après une série d'échecs.",
    "dos_hulk": "regarder, dans les journaux du serveur web visé, si machine_A envoie en rafale des requêtes dont "
                "l'adresse de page et le navigateur annoncé (User-Agent) changent sans cesse.",
    "dos_goldeneye": "regarder, dans les journaux du serveur web visé, si machine_A garde beaucoup de connexions ouvertes "
                     "(Keep-Alive) avec des requêtes qui refusent le cache (no-cache).",
    "dos_slowloris": "regarder, dans l'état du serveur web visé, si beaucoup de connexions de machine_A attendent des "
                     "en-têtes HTTP qui n'arrivent jamais en entier.",
    "dos_slowhttptest": "regarder, dans l'état du serveur web visé, si beaucoup de connexions de machine_A restent occupées "
                        "par une requête envoyée, ou une réponse lue, très lentement.",
    "heartbleed": "contrôler la version d'OpenSSL du serveur visé, et si le correctif de la faille Heartbleed est installé.",
}

# ---------- Consignes et formats ----------
# La consigne de la version 1, plus une phrase
ACTIONS_PROMPT_V2 = ACTIONS_PROMPT + """

Dans la liste, [FREINE] marque les actions qui ralentissent ou arrêtent l'attaque en cours. Si la liste en contient, choisis-en au moins une, celle qui convient le mieux au service visé."""

OBSERVE_PROMPT = """Tu aides un analyste d'un centre de surveillance réseau (SOC). L'enquête n'a pas pu trancher : cet incident est peut-être une fausse alerte. On te donne une technique ATT&CK possible, non confirmée, et une liste d'actions officielles qui servent seulement à observer.

Donne au maximum 3 propositions en tout :
- "verifications" : 1 ou 2 vérifications pour trancher (journaux à lire, machine ou service à identifier, question à poser), sans aucun identifiant ;
- "observations" : 0 à 2 actions de la liste, seulement si elles aident à trancher. "id" est recopié exactement depuis la liste, "explication" dit quoi observer et pourquoi.

Ne propose jamais de blocage, de filtrage ni de changement de configuration, même sous condition. Chaque texte est une seule phrase simple en français, adaptée à cet incident. Si tu cites un chiffre, recopie-le exactement."""

OBSERVE_SCHEMA = {
    "type": "object",
    "properties": {
        "verifications": {"type": "array", "items": {"type": "string"}},
        "observations": ACTIONS_SCHEMA["properties"]["actions"],   # même format : id + explication
    },
    "required": ["verifications", "observations"],
    "additionalProperties": False,
}


def defense_tactics(technique_id):
    """Tactique D3FEND de chaque défense liée à la technique : {"D3-NTF": "Isolate", ...}."""
    tactics = {}
    for defense in get_by_id(technique_id).get("d3fend", []):
        tactics[defense["doc_id"]] = defense["tactic"]
    return tactics


def is_braking(action_id, tactics):
    """Vrai si l'action freine ou arrête l'attaque en cours."""
    return action_id in BRAKING_MITIGATIONS or tactics.get(action_id) in BRAKING_TACTICS


def is_observation(action_id, tactics):
    """Vrai si l'action observe seulement. Une mitigation ATT&CK n'a pas de tactique : la réponse est non."""
    return tactics.get(action_id) == OBSERVE_TACTIC


def forbidden_verb(sentence):
    """Premier verbe interdit trouvé dans la phrase (vide s'il n'y en a pas).

    Ce contrôle dépend d'une liste de mots : une phrase tournée autrement peut passer.
    Les identifiants, eux, sont garantis par le code (keep_official)."""
    for verb in FORBIDDEN_VERBS + FORBIDDEN_FORMS:
        if re.search(r"\b" + verb + r"\b", sentence.lower()):
            return verb
    return ""


def remove_forbidden(actions, warnings):
    """Retire les actions dont la phrase demande autre chose que d'observer. Complète la liste d'avertissements."""
    kept = []
    for action in actions:
        verb = forbidden_verb(action["explication"])
        if verb == "":
            kept.append(action)
        else:
            warnings.append("Proposition retirée, car elle ne fait pas qu'observer (« " + verb + " »).")
    return kept


def list_for_llm(official, tactics):
    """Liste officielle en texte, comme dans la version 1, avec [FREINE] devant les actions concernées."""
    lines = []
    for action_id, action in official.items():
        mark = ""
        if is_braking(action_id, tactics):
            mark = "[FREINE] "
        words = action["description"].split()
        lines.append(mark + action_id + " - " + action["nom"] + " (" + action["type"] + "). " + " ".join(words[:MAX_WORDS]))
    return "\n".join(lines)


def choose_checks_v2(investigation):
    """Technique inconnue : les vérifications de la version 1, puis le contrôle des verbes interdits."""
    result = choose_checks(investigation)
    result["actions"] = remove_forbidden(result["actions"], result["avertissements"])
    if len(result["actions"]) == 0:
        result["actions"] = default_checks()
    return result


def choose_observations(investigation, technique):
    """Règle A : décision « incertain », technique nommée. Vérifications et observations seulement."""
    tactics = defense_tactics(technique["id"])
    allowed = {}
    for action_id, action in official_actions(technique["id"]).items():
        if is_observation(action_id, tactics):
            allowed[action_id] = action
    if len(allowed) == 0:   # rien à observer dans la liste officielle (cas de T1046)
        return choose_checks_v2(investigation)

    user = ("Incident :\n" + incident_facts(investigation)
            + "\n\nCe qui manque selon l'Enquêteur : " + investigation["manque"]
            + "\n\nTechnique possible, non confirmée : " + technique["id"] + " " + technique["nom"]
            + "\n\nListe des actions d'observation :\n" + list_for_llm(allowed, tactics))
    answer, usage = ask_json(OBSERVE_PROMPT, user, OBSERVE_SCHEMA)

    warnings = []
    checks = []
    for sentence in answer["verifications"]:
        checks.append(make_action(CHECK_TYPE, None, "Vérification", sentence))
    checks = remove_forbidden(checks, warnings)
    if len(checks) == 0:   # il faut toujours au moins une vérification
        checks = default_checks()[:1]
        warnings.append("Aucune vérification valable donnée par le LLM : une vérification générale est ajoutée.")

    # keep_official retire tout ID absent de « allowed », donc aussi les filtrages et les mitigations
    observations, rejected = keep_official(answer["observations"], allowed)
    for action_id in rejected:
        warnings.append("Action non permise quand l'enquête est incertaine, retirée : " + action_id)
    observations = remove_forbidden(observations, warnings)

    actions = (checks + observations)[:MAX_ACTIONS]   # les vérifications passent en premier
    return {"actions": actions, "ids_hors_liste": rejected, "avertissements": warnings, **usage}


def first_braking_action(official, tactics):
    """Action qui freine, choisie par le code (None s'il n'y en a pas) : d'abord les mitigations, dans l'ordre écrit."""
    for action_id, sentence in BRAKING_MITIGATIONS.items():
        if action_id in official:
            return make_action(official[action_id]["type"], action_id, official[action_id]["nom"], sentence)
    for action_id, action in official.items():
        if is_braking(action_id, tactics):
            return make_action(action["type"], action_id, action["nom"],
                               "Étudier cette défense officielle, qui peut freiner l'attaque en cours.")
    return None


def ensure_braking(actions, technique_id, warnings):
    """Règle B : ajoute une action qui freine si le LLM n'en a choisi aucune."""
    tactics = defense_tactics(technique_id)
    for action in actions:
        if is_braking(action["id"], tactics):
            return actions
    braking = first_braking_action(official_actions(technique_id), tactics)
    if braking is None:
        warnings.append("La liste officielle de " + technique_id + " ne contient aucune action qui freine l'attaque.")
        return actions
    warnings.append("Le LLM n'a choisi aucune action qui freine l'attaque : " + braking["id"] + " est ajoutée par le code.")
    return [braking] + actions[:MAX_ACTIONS - 1]   # la dernière action du LLM laisse sa place s'il y en avait 3


def choose_actions_v2(investigation, technique):
    """Décision « attaque », technique connue : le LLM choisit dans toute la liste officielle, puis règle B."""
    official = official_actions(technique["id"])
    warnings = []
    rejected = []
    usage = {"cost": 0.0, "seconds": 0.0}
    actions = []
    if len(official) > 0:
        user = ("Incident :\n" + incident_facts(investigation)
                + "\n\nTechnique probable : " + technique["id"] + " " + technique["nom"]
                + "\n\nListe des actions officielles :\n" + list_for_llm(official, defense_tactics(technique["id"])))
        answer, usage = ask_json(ACTIONS_PROMPT_V2, user, ACTIONS_SCHEMA)
        actions, rejected = keep_official(answer["actions"], official)
        for action_id in rejected:
            warnings.append("ID d'action hors de la liste officielle, retiré : " + action_id)
    actions = ensure_braking(actions, technique["id"], warnings)
    if len(actions) == 0:
        actions = default_checks()
        warnings.append("Aucune action officielle utilisable pour " + technique["id"] + " : vérifications générales proposées.")
    return {"actions": actions, "ids_hors_liste": rejected, "avertissements": warnings, **usage}


def d3fend_note_v2(decision, technique_id):
    """Dit clairement si D3FEND ne propose rien (cas de T1046), selon ce que la décision autorise."""
    if technique_id is None or len(defense_tactics(technique_id)) > 0:
        return ""
    note = "D3FEND ne donne aucune défense officielle pour " + technique_id + "."
    if decision == ATTACK:
        return note + " Seules les mitigations ATT&CK sont proposées."
    return note + " Seules des vérifications sont proposées, car l'enquête est incertaine."


def add_rf_check(actions, investigation):
    """Règle C : ajoute la vérification de l'attaque nommée par le RF, en plus des 3 actions.

    Aucun LLM ici. Rien n'est ajouté si le RF dit « inconnu » ou « benign » : ils ne sont pas dans RF_CHECKS."""
    label = investigation["resume"]["indice_random_forest"]["etiquette_majoritaire"]
    if label not in RF_CHECKS:
        return actions
    sentence = "Le RF nomme " + label + ", sans confirmation. Pour tester cette piste : " + RF_CHECKS[label]
    return actions + [make_action(CHECK_TYPE, None, RF_CHECK_NAME, sentence)]


def propose_actions_v2(investigation, technique):
    """Point d'entrée de la version 2. La règle C est ajoutée ensuite par le graphe, même en cas de panne."""
    if technique["id"] is None:
        result = choose_checks_v2(investigation)
    elif investigation["decision"] == ATTACK:
        result = choose_actions_v2(investigation, technique)
    else:   # toute autre décision suit la règle la plus prudente
        result = choose_observations(investigation, technique)

    # Même contrôle des chiffres que dans la version 1
    known = json.dumps([investigation["resume"], investigation["outils"], technique, list(official_ids(technique))],
                       ensure_ascii=False)
    for action in result["actions"]:
        missing = unverified_numbers([action["explication"]], known)
        if len(missing) > 0:
            result["avertissements"].append("Chiffre non vérifié dans une action : " + ", ".join(missing))
    result["note_d3fend"] = d3fend_note_v2(investigation["decision"], technique["id"])
    return result
