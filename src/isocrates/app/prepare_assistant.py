"""Prépare les faits chiffrés lus par l'assistant : un résumé par cas du rejeu (ports, volumes, scores).

À lancer une fois depuis la racine du projet, après prepare_replay.py :
    python src/isocrates/app/prepare_assistant.py

- rejeu.json contient surtout des phrases. Pour compter et comparer, il faut des nombres : ils viennent ici
  des mêmes alertes que celles vues par l'Enquêteur, avec la même fonction get_incident.
- Aucun appel au LLM, 0 $. La vraie étiquette est dans d'autres fichiers, qui ne sont jamais ouverts ici.
- rejeu.json n'est pas modifié.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dossier src

from isocrates.agents import tools
from isocrates.agents.masking import build_machine_names
from isocrates.app.assistant_tools import FACTS_FILE
from isocrates.app.logic import load_replay

SETS = ["val_mesure", "val_nouveaux"]   # les mêmes 47 + 20 incidents que le rejeu


def build_facts(incident_id):
    """Les faits d'un incident. Les adresses restent sur cet ordinateur : elles servent au masquage."""
    flows = tools.incident_flows(incident_id)
    summary = tools.get_incident(incident_id)
    addresses = {}   # machine_A -> adresse, comme dans le rapport
    for ip, name in build_machine_names(flows).items():
        addresses[name] = str(ip)
    all_ports = []
    for port in sorted(flows["dst_port"].unique()):
        all_ports.append(int(port))
    return {
        "adresses": addresses,
        "nb_flux": summary["nb_flux_en_alerte"],
        "duree_s": summary["duree_s"],
        "nb_machines_contactees": summary["nb_machines_contactees"],
        "machines_les_plus_contactees": summary["machines_les_plus_contactees"][:3],
        "zone_source": summary["zone_source"],
        "nb_ports_contactes": summary["nb_ports_contactes"],
        "ports_les_plus_contactes": summary["ports_les_plus_contactes"],
        "tous_les_ports": all_ports,
        "score_anomalie_max": summary["score_anomalie"]["max"],
        "seuil_alerte": summary["score_anomalie"]["seuil_alerte"],
    }


def main():
    numbers = {}
    for incident in load_replay()["incidents"]:
        numbers[incident["id"]] = incident["numero"]
    facts = {}
    for set_name in SETS:
        tools.load_data(set_name)
        for incident_id in sorted(tools._data["alertes"]["incident"].unique()):
            facts[numbers[incident_id]] = build_facts(incident_id)
    assert set(facts) == set(numbers.values()), "les faits et le rejeu n'ont pas les mêmes cas"
    with open(FACTS_FILE, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(facts.items())), f, ensure_ascii=False, indent=1)
    print("Écrit :", FACTS_FILE, "·", len(facts), "cas · 0 $")


if __name__ == "__main__":
    main()
