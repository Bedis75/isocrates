"""Agent Rapport : le document que lit l'analyste, au format imposé (Pydantic).

Le code remplit tous les champs : décision, preuves, identifiants, noms, actions, avertissements.
Le LLM écrit seulement le résumé, et les chiffres de ce résumé sont contrôlés.
Les vraies IP sont remises à la fin, après le dernier appel au LLM.
"""
import json
import re
from typing import Literal

from pydantic import BaseModel

from isocrates.agents.investigator import FALSE_ALERT, unverified_numbers
from isocrates.agents.json_call import ask_json
from isocrates.agents.masking import build_machine_names
from isocrates.agents.tools import incident_flows

SUMMARY_PROMPT = """Tu écris le résumé d'un rapport d'incident pour un analyste d'un centre de surveillance réseau (SOC). La décision est déjà prise : tu ne la changes pas et tu ne la discutes pas.

Écris 2 à 4 phrases simples en français : ce qui s'est passé (qui, vers quoi, combien), la décision et sa raison principale, puis la technique et ce qui est proposé, s'il y en a.

Utilise seulement les informations reçues. Recopie les chiffres exactement, sans calcul, sans arrondi et sans conversion. Garde les noms machine_A, machine_B. Si la décision ou la technique est "incertain", dis-le clairement. Les actions sont seulement proposées : n'écris jamais qu'une action a été faite."""

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {"resume": {"type": "string"}},
    "required": ["resume"],
    "additionalProperties": False,
}


class Technique(BaseModel):
    """Technique ATT&CK. id est vide quand elle est incertaine."""
    id: str | None
    nom: str


class Action(BaseModel):
    """Une action proposée. « proposée » est le seul statut possible ici."""
    type: Literal["mitigation ATT&CK", "défense D3FEND", "vérification"]
    id: str | None
    nom: str
    explication: str
    statut: Literal["proposée"]


class Rapport(BaseModel):
    """Format imposé du rapport : Pydantic refuse un champ absent ou une valeur imprévue."""
    incident: str
    resume: str
    decision: Literal["attaque", "incertain", "fausse_alerte"]
    confiance: Literal["faible", "moyenne", "forte"]
    preuves: list[str]
    technique: Technique | None        # vide pour une fausse alerte
    actions: list[Action]
    note_d3fend: str
    manque: str
    avertissements: list[str]
    pannes: list[str]                  # ce qui n'a pas marché, avec la raison
    a_lire_par_analyste: bool
    validation_humaine: Literal["en attente"]


def summary_without_llm(investigation):
    """Résumé écrit par le code, quand le LLM ne répond pas."""
    facts = investigation["resume"]
    text = "Résumé automatique (le LLM n'a pas répondu). Décision : " + investigation["decision"] + "."
    if "nb_flux_en_alerte" in facts:
        text += (" machine_A : " + str(facts["nb_flux_en_alerte"]) + " flux en alerte vers "
                 + str(facts["nb_machines_contactees"]) + " machine(s) et " + str(facts["nb_ports_contactes"]) + " port(s).")
    return text


def write_summary(investigation, technique, response):
    """Demande le résumé au LLM. Renvoie (résumé, chiffres non vérifiés, coût et durée)."""
    content = {
        "incident": investigation["resume"],
        "decision": investigation["decision"],
        "confiance": investigation["confiance"],
        "preuves": investigation["preuves"],
        "technique": technique,
        "actions_proposees": response["actions"],
        "manque": investigation["manque"],
    }
    answer, usage = ask_json(SUMMARY_PROMPT, json.dumps(content, ensure_ascii=False), SUMMARY_SCHEMA)

    # On compare aux données d'origine, pas aux preuves : elles viennent du LLM et peuvent contenir une erreur
    ids = [action["id"] for action in response["actions"]]
    known = json.dumps([investigation["resume"], investigation["outils"], technique, ids], ensure_ascii=False)
    return answer["resume"], unverified_numbers([answer["resume"]], known), usage


def build_report(investigation, technique, response, summary, warnings, failures):
    """Remplit le format imposé. Un incident en panne est toujours à lire par l'analyste."""
    to_read = investigation["decision"] != FALSE_ALERT or len(failures) > 0
    return Rapport(
        incident=investigation["incident"], resume=summary, decision=investigation["decision"],
        confiance=investigation["confiance"], preuves=investigation["preuves"], technique=technique,
        actions=response["actions"], note_d3fend=response["note_d3fend"], manque=investigation["manque"],
        avertissements=warnings, pannes=failures, a_lire_par_analyste=to_read, validation_humaine="en attente",
    )


def restore_ips(report, incident_id):
    """Remet les vraies IP dans tous les textes : « machine_B » devient « machine_B (adresse) ».

    À appeler seulement après le dernier appel au LLM. Ce rapport reste sur l'ordinateur de l'analyste."""
    ip_by_name = {}
    for ip, name in build_machine_names(incident_flows(incident_id)).items():
        ip_by_name[name] = str(ip)

    def add_ip(match):
        name = match.group(0)
        if name in ip_by_name:
            return name + " (" + ip_by_name[name] + ")"
        return name + " (machine inconnue)"   # nom inventé par le LLM

    # Le rapport entier est un texte JSON : un seul remplacement suffit pour tous les champs
    text = re.sub(r"machine_[A-Z]+", add_ip, report.model_dump_json())
    return Rapport.model_validate_json(text)


def report_to_markdown(report):
    """Le rapport en texte lisible."""
    lines = ["### Rapport " + report.incident, "", report.resume, ""]
    lines.append("- **Décision :** " + report.decision + " (confiance " + report.confiance + ")")
    if report.technique is not None:
        name = report.technique.nom
        if report.technique.id is not None:
            name = report.technique.id + " · " + name
        lines.append("- **Technique ATT&CK :** " + name)
    lines.append("- **À lire par l'analyste :** " + ("oui" if report.a_lire_par_analyste else "non, sauf contrôle"))
    lines.append("- **Validation humaine :** " + report.validation_humaine)
    lines.append("\n**Preuves**\n")
    for fact in report.preuves:
        lines.append("- " + fact)
    if len(report.actions) > 0:
        lines.append("\n**Actions proposées (aucune n'est exécutée)**\n")
        for action in report.actions:
            label = action.nom
            if action.id is not None:
                label = action.id + " · " + action.nom
            lines.append("- [" + action.statut + "] **" + label + "** (" + action.type + ") : " + action.explication)
    if report.note_d3fend != "":
        lines.append("\n" + report.note_d3fend)
    lines.append("\n**Ce qui manque :** " + report.manque)
    for warning in report.avertissements:
        lines.append("\n**Avertissement :** " + warning)
    for failure in report.pannes:
        lines.append("\n**Panne :** " + failure)
    return "\n".join(lines)
