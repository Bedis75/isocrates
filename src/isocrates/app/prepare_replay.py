"""Prépare le fichier lu par l'interface : les 67 incidents de val, déjà traités par les agents.

À lancer depuis la racine du projet :
    python src/isocrates/app/prepare_replay.py

- run_soc(incident, "v2") est rejoué avec le cache : 0 $. Un appel qui n'est pas dans le cache est
  bloqué avant l'API, et le script s'arrête.
- La vraie étiquette n'est ni lue pour choisir quoi que ce soit, ni enregistrée.
- Des ajouts sont faits ici par le code, sans LLM (voir complete_actions).
"""
import json
import os
import sys
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"   # aucun téléchargement : les modèles de recherche sont déjà sur le disque
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dossier src

import pandas as pd

from isocrates.agents import llm, tools
from isocrates.agents.investigator import ATTACK, FALSE_ALERT, UNCERTAIN
from isocrates.agents.prepare import build_alerts
from isocrates.agents.report_agent import Rapport, restore_ips
from isocrates.agents.response_agent import CHECK_TYPE, default_checks, official_actions
from isocrates.agents.response_agent_v2 import (RF_CHECKS, defense_tactics, first_braking_action,
                                                is_braking, is_observation)
from isocrates.agents.soc_graph import run_soc
from isocrates.app.logic import BY_AGENTS, BY_CODE, CHECK, ACTION, REPLAY_FILE
from isocrates.ml.data import TS
from isocrates.ml.fusion import to_time_text
from isocrates.ml.priority import add_scores, worst_rank
from isocrates.ml.supervised import load_sets

SETS = ["val_mesure", "val_nouveaux"]   # 47 + 20 incidents
CONDITION_TEXT = "Possible seulement si la vérification confirme. "


class BlockedApi:
    """Remplace le client de l'API : refuse tout appel et en garde la trace. La clé n'est jamais lue."""

    def __init__(self):
        self.messages = self   # le vrai client s'utilise avec client.messages.create(...)
        self.n_blocked = 0

    def create(self, **request):
        self.n_blocked += 1
        raise RuntimeError("appel absent du cache, bloqué")


def priority_ranks():
    """Rang de priorité (rang_combine, notebook 05b) des 197 incidents de val. 1 = à lire en premier.

    Le notebook 05b n'a pas enregistré ces rangs pour val : ils sont recalculés avec le même code.
    Renvoie {(IP source, heure du premier flux): rang}. Ce couple identifie un incident sans son numéro."""
    sets, features = load_sets(["val"])   # seul val est lu
    alerts, _, _ = build_alerts(sets["val"], features)   # la vérité (2e valeur) est ignorée
    rows = []
    for _, flows in alerts.groupby("incident"):
        rows.append({"cle": (flows["src_addr"].iloc[0], flows[TS].min()),
                     "nb_flux": len(flows),
                     "score_max": round(float(flows["score_anomalie"].max()), 4)})   # même arrondi qu'en 05b
    table = add_scores(pd.DataFrame(rows))
    ranks = {}
    for key, rank in zip(table["cle"], worst_rank(table["rang_combine"])):
        ranks[key] = int(rank)
    return ranks


def complete_actions(report, rf_label):
    """Ajoute, sans LLM, ce que l'interface doit montrer en plus.

    Renvoie (actions, nombre d'actions données par les agents, note pour l'analyste).
    1. « attaque » ou « fausse alerte » sans aucune vérification : les vérifications générales. Sinon l'analyste
       ne pourrait rien confirmer, ni contrôler une alerte que l'Enquêteur a écartée.
    2. « incertain », technique connue, attaque nommée par le RF : la première action officielle qui freine.
    3. « incertain », attaque nommée par le RF, mais technique incertaine : rien, et on le dit."""
    actions = [action.model_dump() for action in report.actions]
    n_from_agents = len(actions)
    note = ""

    if report.decision in [ATTACK, FALSE_ALERT]:
        n_checks = 0
        for action in actions:
            if action["type"] == CHECK_TYPE:
                n_checks += 1
        if n_checks == 0:
            actions = actions + default_checks()
            note = "Aucune vérification dans le rapport : deux vérifications générales sont ajoutées par le code."

    if report.decision == UNCERTAIN and rf_label in RF_CHECKS:
        if report.technique.id is None:
            note = ("La technique est incertaine : le code n'ajoute aucune action qui freine. "
                    "L'étiquette du RF ne suffit pas pour en choisir une.")
        else:
            official = official_actions(report.technique.id)
            braking = first_braking_action(official, defense_tactics(report.technique.id))
            if braking is None:
                note = "La liste officielle de cette technique ne contient aucune action qui freine."
            else:
                braking["explication"] = CONDITION_TEXT + braking["explication"]
                actions = actions + [braking]
                note = "Une action qui freine est ajoutée par le code. " + CONDITION_TEXT.strip()
    return actions, n_from_agents, note


def build_elements(masked_report, incident_id, rf_label):
    """Rapport avec les vraies IP, et liste des éléments à décider (vérifications et actions)."""
    actions, n_from_agents, note = complete_actions(masked_report, rf_label)
    completed = Rapport.model_validate({**masked_report.model_dump(), "actions": actions})
    report = restore_ips(completed, incident_id).model_dump()   # les phrases ajoutées reçoivent aussi les IP

    tactics = {}
    if masked_report.technique is not None and masked_report.technique.id is not None:
        tactics = defense_tactics(masked_report.technique.id)
    elements = []
    # « à confirmer » = toute action qui change le système, donc tout sauf les vérifications et les observations.
    # Certaines freinent aussi l'attaque (filtrage), d'autres non (double authentification).
    for position, action in enumerate(report.pop("actions")):
        kind = ACTION
        if action["type"] == CHECK_TYPE:
            kind = CHECK
        to_confirm = kind == ACTION and not is_observation(action["id"], tactics)
        origin = BY_AGENTS
        if position >= n_from_agents:
            origin = BY_CODE
        elements.append({"cle": "E" + str(position + 1), "genre": kind, "type": action["type"], "id": action["id"],
                         "nom": action["nom"], "explication": action["explication"],
                         "freine": is_braking(action["id"], tactics), "a_confirmer": to_confirm, "origine": origin})
    return report, elements, note


def build_incident(incident_id, ranks):
    """Tout ce que l'interface affiche pour un incident."""
    result = run_soc(incident_id, "v2")
    flows = tools.incident_flows(incident_id)
    start = flows[TS].min()
    hint = tools.rf_hint(flows)
    report, elements, note = build_elements(result["rapport_masque"], incident_id, hint["etiquette_majoritaire"])
    cost = 0.0
    for output in result["trace"].values():
        cost += output["cost"]
    return {
        "id": incident_id,
        "debut_us": int(start),
        "debut_utc": to_time_text(start, "UTC"),
        "rang": ranks[(flows["src_addr"].iloc[0], start)],
        "rf": {"etiquette": hint["etiquette_majoritaire"], "part_pct": float(hint["part_pct"])},
        "cout_dollars": round(cost, 6),
        "rapport": report,
        "elements": elements,
        "note_du_code": note,
    }


def main():
    spending_before = llm.read_spending()
    api = BlockedApi()
    llm._client["client"] = api

    ranks = priority_ranks()
    incidents = []
    for set_name in SETS:
        tools.load_data(set_name)
        for incident_id in sorted(tools._data["alertes"]["incident"].unique()):
            incidents.append(build_incident(incident_id, ranks))
            if api.n_blocked > 0:
                raise SystemExit("Arrêt : " + incident_id + " demande un appel absent du cache. Rien n'est enregistré.")
        print(set_name, ": terminé,", len(incidents), "incidents au total")
    assert llm.read_spending() == spending_before

    def start_time(incident):
        return incident["debut_us"]

    incidents.sort(key=start_time)   # ordre d'arrivée
    for position, incident in enumerate(incidents):
        incident["numero"] = "cas_" + str(position + 1).zfill(2)   # montré à l'écran à la place de « id »
    REPLAY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(REPLAY_FILE, "w", encoding="utf-8") as f:
        json.dump({"nb_incidents_val": len(ranks), "incidents": incidents}, f, ensure_ascii=False, indent=2)
    print("Écrit :", REPLAY_FILE, "·", len(incidents), "incidents · 0 $ dépensé")


if __name__ == "__main__":
    main()
