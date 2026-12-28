"""Prépare les données de l'Enquêteur : alertes de val, et référence du trafic normal (train seulement)."""
import json

import numpy as np
import pandas as pd
import torch

from isocrates.ml.anomaly import Autoencoder, reconstruction_error
from isocrates.ml.data import BENIGN, LABEL, TS, TS_PER_SECOND
from isocrates.ml.fusion import fuse, number_incidents
from isocrates.ml.supervised import MODELS, PROCESSED, load_model, signed_log

AGENT_DIR = PROCESSED / "enqueteur"

# Colonnes comparées au trafic normal, avec un nom lisible pour le LLM
FLOW_COLUMNS = {
    "flow_duration": "duree_flux_s",
    "fwd_pkt_cnt": "paquets_envoyes",
    "bwd_pkt_cnt": "paquets_recus",
    "fwd_pkt_len_tot": "octets_envoyes",
    "bwd_pkt_len_tot": "octets_recus",
    "iat_max": "plus_longue_pause_s",
    "flag_rst": "paquets_RST",
    "w_conn": "connexions_par_minute",
    "w_dst_ports": "ports_differents_par_minute",
    "w_dst_hosts": "machines_differentes_par_minute",
    "w_rst_rate": "part_RST_par_minute",
    "ae_score": "score_anomalie",
}
INCIDENT_COLUMNS = ["nb_flux", "duree_s", "nb_ports", "nb_machines", "score_max"]


def detect(df, features):
    """Applique les modèles figés (RF, autoencodeur, fusion), comme dans le notebook 05."""
    rf = load_model("rf")
    meta = load_model("autoencoder_meta")
    autoencoder = Autoencoder(len(features), meta["latent_size"])
    autoencoder.load_state_dict(torch.load(MODELS / "autoencoder.pt"))

    X = df[features].to_numpy(np.float32)
    df["rf_label"] = rf.predict(X)
    df["ae_score"] = reconstruction_error(autoencoder, meta["scaler"].transform(signed_log(X)))
    df["final"], df["source"] = fuse(df["rf_label"].to_numpy(), df["ae_score"].to_numpy(), meta["threshold"])
    return df, float(meta["threshold"])


def readable_flows(df):
    """Garde les colonnes utiles à l'agent, avec leurs noms lisibles et les durées en secondes."""
    table = df[["src_addr", "dst_addr", "dst_port", "ip_prot", TS, "final"]].copy()
    for column, name in FLOW_COLUMNS.items():
        table[name] = df[column].astype(float)
        if name.endswith("_s"):
            table[name] = table[name] / TS_PER_SECOND   # µs -> secondes
    return table


def incident_size(flows):
    """Les 5 mesures qui décrivent la taille d'un incident."""
    return {
        "nb_flux": len(flows),
        "duree_s": float((flows[TS].max() - flows[TS].min()) / TS_PER_SECOND),
        "nb_ports": int(flows["dst_port"].nunique()),
        "nb_machines": int(flows["dst_addr"].nunique()),
        "score_max": float(flows["score_anomalie"].max()),
    }


def build_alerts(df, features):
    """Alertes regroupées en incidents. Renvoie (alertes SANS vraie étiquette, vérité par incident, seuil)."""
    df, threshold = detect(df, features)
    alerts = number_incidents(df[df["final"] != BENIGN])
    truth = {}
    for number, labels in alerts.groupby("incident")[LABEL]:
        truth[int(number)] = {}
        for label, count in labels.value_counts().items():
            truth[int(number)][str(label)] = int(count)
    table = readable_flows(alerts)
    table["incident"] = alerts["incident"]
    return table, truth, threshold


def build_normal_reference(train, features):
    """Référence du trafic normal, sur le benign de TRAIN seulement.

    Renvoie (valeurs triées par colonne pour les flux normaux, mesures des fausses alertes de train)."""
    benign = train[train[LABEL] == BENIGN].copy()
    benign, _ = detect(benign, features)
    flows = readable_flows(benign)
    sorted_values = {}
    for name in FLOW_COLUMNS.values():
        sorted_values[name] = np.sort(flows[name].to_numpy())

    # Les alertes sur ce trafic normal sont des fausses alertes : quelle taille ont leurs incidents ?
    false_alerts = number_incidents(benign[benign["final"] != BENIGN])
    table = readable_flows(false_alerts)
    table["incident"] = false_alerts["incident"]
    rows = []
    for _, incident_flows in table.groupby("incident"):
        rows.append(incident_size(incident_flows))
    return sorted_values, pd.DataFrame(rows)


def save_reference(sorted_values, false_incidents):
    AGENT_DIR.mkdir(exist_ok=True)
    np.savez_compressed(AGENT_DIR / "normal_flux.npz", **sorted_values)
    false_incidents.to_parquet(AGENT_DIR / "normal_incidents.parquet")


def save_alerts(alerts, truth, public_ids, threshold, set_name):
    """Enregistre les incidents choisis sous leur numéro public. La vérité va dans un fichier séparé."""
    kept = alerts[alerts["incident"].isin(list(public_ids))].copy()
    kept["incident"] = kept["incident"].map(public_ids)
    kept.to_parquet(AGENT_DIR / ("alertes_" + set_name + ".parquet"))
    public_truth = {}
    for number, public_id in public_ids.items():
        public_truth[public_id] = truth[number]
    with open(AGENT_DIR / ("verite_" + set_name + ".json"), "w", encoding="utf-8") as f:
        json.dump(public_truth, f, indent=2, ensure_ascii=False)
    with open(AGENT_DIR / "seuil.json", "w", encoding="utf-8") as f:
        json.dump({"seuil": threshold}, f)
    return public_truth
