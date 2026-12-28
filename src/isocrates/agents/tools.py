"""Les 3 outils de l'agent Enquêteur. Chaque outil renvoie un dictionnaire déjà masqué.

La vraie étiquette n'est pas dans les données lues ici : elle est dans un fichier séparé.
"""
import json

import numpy as np
import pandas as pd

from isocrates.agents.masking import build_machine_names, machine_zone
from isocrates.agents.prepare import AGENT_DIR, FLOW_COLUMNS, INCIDENT_COLUMNS, incident_size
from isocrates.ml.data import TS, TS_PER_SECOND
from isocrates.ml.fusion import UNKNOWN

PROTOCOLS = {1: "ICMP", 6: "TCP", 17: "UDP"}
MAX_FLOWS = 10
TOP_N = 5

_data = {}   # données chargées une seule fois


def load_data(set_name):
    """Charge les alertes d'un ensemble et la référence du trafic normal."""
    _data["alertes"] = pd.read_parquet(AGENT_DIR / ("alertes_" + set_name + ".parquet"))
    _data["normal_flux"] = dict(np.load(AGENT_DIR / "normal_flux.npz"))
    _data["normal_incidents"] = pd.read_parquet(AGENT_DIR / "normal_incidents.parquet")
    with open(AGENT_DIR / "seuil.json", encoding="utf-8") as f:
        _data["seuil"] = json.load(f)["seuil"]


def incident_flows(incident_id):
    """Les flux d'un incident, dans l'ordre du temps."""
    alerts = _data["alertes"]
    flows = alerts[alerts["incident"] == incident_id].sort_values(TS, kind="stable")
    if len(flows) == 0:
        raise ValueError("incident inconnu : " + str(incident_id))
    return flows


def rounded(value):
    """3 chiffres après la virgule suffisent, et le LLM recopie mieux des nombres courts."""
    return round(float(value), 3)


def rf_hint(flows):
    """Étiquette majoritaire donnée par le détecteur, avec sa part. Un indice, jamais une preuve."""
    counts = flows["final"].value_counts()
    label = str(counts.index[0])
    if label == UNKNOWN:
        meaning = "Le Random Forest n'a reconnu aucune attaque connue ; seul le détecteur d'anomalies a réagi."
    else:
        meaning = "Le Random Forest trouve que ces flux ressemblent à cette attaque. Il se trompe souvent de nom."
    return {
        "etiquette_majoritaire": label,
        "part_pct": round(100 * counts.iloc[0] / len(flows), 1),
        "sens": meaning,
        "avertissement": "Indice non vérifié, à confronter aux autres faits.",
    }


def get_incident(incident_id):
    """Résumé masqué d'un incident."""
    flows = incident_flows(incident_id)
    names = build_machine_names(flows)
    source_ip = flows["src_addr"].iloc[0]

    machines = []
    for ip, count in flows["dst_addr"].value_counts().head(TOP_N).items():
        machines.append({"machine": names[ip], "zone": machine_zone(ip), "nb_flux": int(count)})
    ports = []
    for port, count in flows["dst_port"].value_counts().head(TOP_N).items():
        ports.append({"port": int(port), "nb_flux": int(count)})
    protocols = {}
    for number, count in flows["ip_prot"].value_counts().items():
        protocols[PROTOCOLS.get(int(number), "protocole " + str(int(number)))] = int(count)

    size = incident_size(flows)
    return {
        "incident": incident_id,
        "machine_source": names[source_ip],
        "zone_source": machine_zone(source_ip),
        "duree_s": rounded(size["duree_s"]),
        "nb_flux_en_alerte": size["nb_flux"],
        "nb_machines_contactees": size["nb_machines"],
        "machines_les_plus_contactees": machines,
        "nb_ports_contactes": size["nb_ports"],
        "ports_les_plus_contactes": ports,
        "protocoles": protocols,
        "score_anomalie": {
            "max": rounded(size["score_max"]),
            "moyen": rounded(flows["score_anomalie"].mean()),
            "seuil_alerte": rounded(_data["seuil"]),
        },
        "maximum_par_minute_de_la_source": {
            "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. "
                    "Un poste ordinaire contacte souvent des dizaines de machines par minute.",
            "connexions": rounded(flows["connexions_par_minute"].max()),
            "ports_differents": rounded(flows["ports_differents_par_minute"].max()),
            "machines_differentes": rounded(flows["machines_differentes_par_minute"].max()),
            "part_RST": rounded(flows["part_RST_par_minute"].max()),
        },
        "indice_random_forest": rf_hint(flows),
    }


def shares(sorted_values, value):
    """Parts (en %) des valeurs de référence plus petites que `value`, égales, et plus grandes."""
    n = len(sorted_values)
    smaller = np.searchsorted(sorted_values, value, side="left")
    larger = n - np.searchsorted(sorted_values, value, side="right")
    equal = n - smaller - larger
    return round(100 * smaller / n, 1), round(100 * equal / n, 1), round(100 * larger / n, 1)


def compare_to_normal(incident_id):
    """Position de l'incident par rapport au trafic normal de référence (benign de train seulement)."""
    flows = incident_flows(incident_id)

    flow_rows = []
    for name in FLOW_COLUMNS.values():
        median = flows[name].median()
        smaller, equal, larger = shares(_data["normal_flux"][name], median)
        flow_rows.append({"mesure": name, "mediane_incident": rounded(median),
                          "mediane_normale": rounded(np.median(_data["normal_flux"][name])),
                          "normaux_plus_petits_pct": smaller, "normaux_egaux_pct": equal,
                          "normaux_plus_grands_pct": larger})

    size = incident_size(flows)
    incident_rows = []
    for name in INCIDENT_COLUMNS:
        reference = np.sort(_data["normal_incidents"][name].to_numpy())
        smaller, equal, larger = shares(reference, size[name])
        incident_rows.append({"mesure": name, "valeur_incident": rounded(size[name]),
                              "mediane_fausses_alertes": rounded(np.median(reference)),
                              "fausses_alertes_plus_petites_pct": smaller, "fausses_alertes_egales_pct": equal,
                              "fausses_alertes_plus_grandes_pct": larger})
    return {
        "incident": incident_id,
        "flux_compares_aux_flux_normaux": flow_rows,
        "incident_compare_aux_fausses_alertes_passees": incident_rows,
        "nb_fausses_alertes_de_reference": len(_data["normal_incidents"]),
        "attention": "Les flux d'un incident ont été choisis parce qu'ils semblaient anormaux. Des valeurs rares y sont "
                     "donc attendues, même pour une fausse alerte. La comparaison aux fausses alertes passées est plus parlante.",
    }


def get_flows(incident_id, n):
    """Quelques flux lisibles, répartis du début à la fin de l'incident (10 au maximum)."""
    flows = incident_flows(incident_id)
    names = build_machine_names(flows)
    n = max(1, min(int(n), MAX_FLOWS, len(flows)))
    positions = np.linspace(0, len(flows) - 1, n).round().astype(int)
    start = flows[TS].min()

    rows = []
    for position in positions:
        flow = flows.iloc[position]
        row = {
            "temps_s": rounded((flow[TS] - start) / TS_PER_SECOND),
            "destination": names[flow["dst_addr"]],
            "zone": machine_zone(flow["dst_addr"]),
            "port": int(flow["dst_port"]),
            "protocole": PROTOCOLS.get(int(flow["ip_prot"]), str(int(flow["ip_prot"]))),
        }
        for name in FLOW_COLUMNS.values():
            row[name] = rounded(flow[name])
        rows.append(row)
    return {"incident": incident_id, "nb_flux_total": len(flows), "flux": rows}


def run_tool(name, arguments):
    """Lance l'outil demandé par le LLM. Une demande invalide renvoie une erreur lisible."""
    try:
        if name == "get_incident":
            return get_incident(arguments["incident_id"])
        if name == "compare_to_normal":
            return compare_to_normal(arguments["incident_id"])
        if name == "get_flows":
            return get_flows(arguments["incident_id"], arguments["n"])
        return {"erreur": "outil inconnu : " + str(name)}
    except (KeyError, ValueError, TypeError) as error:
        return {"erreur": str(error)}


INCIDENT_ID = {"type": "string", "description": "Identifiant de l'incident, par exemple incident_01"}
TOOL_DEFINITIONS = [
    {
        "name": "get_incident",
        "description": "Résumé de l'incident : machines, ports, volumes, durée, score d'anomalie, et l'étiquette majoritaire "
                       "du Random Forest (un simple indice).",
        "input_schema": {"type": "object", "properties": {"incident_id": INCIDENT_ID}, "required": ["incident_id"],
                         "additionalProperties": False},
    },
    {
        "name": "compare_to_normal",
        "description": "Situe l'incident par rapport au trafic normal passé, puis par rapport aux fausses alertes passées.",
        "input_schema": {"type": "object", "properties": {"incident_id": INCIDENT_ID}, "required": ["incident_id"],
                         "additionalProperties": False},
    },
    {
        "name": "get_flows",
        "description": "Quelques flux de l'incident, répartis du début à la fin : temps, destination, port, octets, pauses.",
        "input_schema": {"type": "object",
                         "properties": {"incident_id": INCIDENT_ID,
                                        "n": {"type": "integer", "description": "Nombre de flux, de 1 à 10"}},
                         "required": ["incident_id", "n"], "additionalProperties": False},
    },
]
