"""Transformer qui lit les flux d'une même machine dans l'ordre du temps (notebook 04d).

Idée : comme l'autoencodeur, il apprend le trafic NORMAL et son erreur sert de score d'anomalie.
Différence : pour juger un flux, il regarde aussi les flux précédents de la même IP source,
dans la même journée et le même ensemble. Il ne voit jamais un flux suivant.

L'adresse IP sert à regrouper les flux, elle n'entre jamais dans le modèle (règle 4).
Les règles (grille, critère, décision) sont dans eval/regles_transformer_sequences.json.
"""
import copy
import time

import joblib
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler

from isocrates.ml.anomaly import fit_autoencoder, reconstruction_error
from isocrates.ml.data import BENIGN, LABEL, TS, TS_PER_SECOND
from isocrates.ml.prepare import WINDOW_COLS
from isocrates.ml.supervised import MODELS, PROCESSED, signed_log

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
EXTRA_COLS = ["seconds_since_previous", "same_dst_as_previous"]   # les 2 informations en plus


# ---------- 1. Données ----------

def add_history_columns(table):
    """Trie les flux par jour, IP source et temps, puis ajoute :
      rank                   : nombre de flux précédents de cette IP (0 = premier flux)
      seconds_since_previous : temps depuis le flux précédent (0 pour le premier)
      same_dst_as_previous   : 1 si la machine contactée est la même que juste avant, sinon 0
    """
    table = table.sort_values(["day", "src_addr", TS], kind="stable").reset_index(drop=True)
    groups = table.groupby(["day", "src_addr"], sort=False)
    table["rank"] = groups.cumcount()

    seconds = groups[TS].diff() / TS_PER_SECOND
    table["seconds_since_previous"] = seconds.fillna(0).astype("float32")

    previous_dst = groups["dst_addr"].shift()
    same_dst = (table["dst_addr"] == previous_dst).fillna(False)
    table["same_dst_as_previous"] = same_dst.astype("float32")
    return table


def load_flows(name, features, benign_only=False):
    """Charge un ensemble ("train", "val"...) trié par machine et par temps.
    benign_only=True retire les attaques AVANT de construire l'histoire (entraînement)."""
    columns = features + ["day", "src_addr", "dst_addr", TS, LABEL]
    table = pd.read_parquet(PROCESSED / f"{name}.parquet", columns=columns)
    table[LABEL] = table[LABEL].astype(str)
    if benign_only:
        table = table[table[LABEL] == BENIGN]
    return add_history_columns(table)


def first_positions(table):
    """Pour chaque flux : numéro de ligne du premier flux de sa machine ce jour-là."""
    return np.arange(len(table)) - table["rank"].to_numpy()


def make_sequences(Z, starts, positions, length):
    """Construit les séquences qui se terminent aux lignes `positions`.
    Z reste une seule fois en mémoire : on fabrique des numéros de ligne, puis on lit Z.
    Renvoie (séquences, remplissage) ; remplissage = True là où il n'y a pas de flux."""
    steps = torch.arange(-(length - 1), 1, device=Z.device)   # ex. longueur 4 : -3, -2, -1, 0
    rows = positions.unsqueeze(1) + steps                     # jamais plus loin que le flux courant
    padding = rows < starts[positions].unsqueeze(1)           # avant le premier flux de la machine
    sequences = Z[rows.clamp(min=0)]
    sequences[padding] = 0
    return sequences, padding


# ---------- 2. Modèle ----------

class SequenceTransformer(nn.Module):
    """Reconstruit le flux courant à partir des flux précédents.

    latent_size = 8 : mode « goulot ». Le flux courant est résumé en 8 nombres.
    latent_size = 0 : mode « prédiction ». Le flux courant est caché, il faut le deviner.
    Dans les deux cas, le réseau ne peut pas recopier le flux courant tel quel.
    """

    def __init__(self, n_features, length, size=64, latent_size=8, n_layers=2, n_heads=4):
        super().__init__()
        self.latent_size = latent_size
        # Entrée du passé : transforme chaque flux précédent en un vecteur de `size` nombres
        self.embed = nn.Linear(n_features, size)
        if latent_size > 0:
            # Goulot : résume le flux courant, puis remet ce résumé à la taille `size`
            self.squeeze = nn.Sequential(nn.Linear(n_features, 64), nn.ReLU(), nn.Linear(64, latent_size))
            self.expand = nn.Linear(latent_size, size)
        else:
            # Prédiction : le même vecteur appris remplace tous les flux courants
            self.hidden_flow = nn.Parameter(torch.zeros(size))
        # Position : dit au réseau si un flux est juste avant ou loin dans le passé
        self.position = nn.Parameter(torch.randn(length, size) * 0.02)
        # Transformer : chaque flux regarde les autres et retient ce qui l'aide (attention)
        layer = nn.TransformerEncoderLayer(size, n_heads, dim_feedforward=2 * size, dropout=0.0,
                                           batch_first=True, norm_first=True)
        self.transformer = nn.TransformerEncoder(layer, n_layers, norm=nn.LayerNorm(size),
                                                 enable_nested_tensor=False)
        # Sortie : retrouve les colonnes du flux courant
        self.decoder = nn.Sequential(nn.Linear(size, 64), nn.ReLU(), nn.Linear(64, n_features))

    def forward(self, sequences, padding):
        past = self.embed(sequences[:, :-1])
        if self.latent_size > 0:
            current = self.expand(self.squeeze(sequences[:, -1]))
        else:
            current = self.hidden_flow.expand(len(sequences), -1)
        tokens = torch.cat([past, current.unsqueeze(1)], dim=1) + self.position
        output = self.transformer(tokens, src_key_padding_mask=padding)
        return self.decoder(output[:, -1])      # on lit seulement la place du flux courant


# ---------- 3. Entraînement et score ----------

def predict(model, sequences, padding):
    """Passe dans le réseau. Sur la carte graphique, les calculs internes se font sur 16 bits
    au lieu de 32 : deux fois plus rapide. L'erreur est ensuite calculée sur 32 bits."""
    with torch.autocast(sequences.device.type, torch.bfloat16, enabled=sequences.device.type == "cuda"):
        output = model(sequences, padding)
    return output.float()


def sequence_error(model, Z, starts, length, positions=None, batch_size=4096):
    """Score d'anomalie : erreur quadratique moyenne sur le flux courant (un score par flux)."""
    if positions is None:
        positions = torch.arange(len(Z), device=Z.device)
    model.eval()
    errors = []
    with torch.no_grad():
        for batch in positions.split(batch_size):
            sequences, padding = make_sequences(Z, starts, batch, length)
            reconstruction = predict(model, sequences, padding)
            errors.append(((reconstruction - sequences[:, -1]) ** 2).mean(dim=1))
    return torch.cat(errors).cpu().numpy()


def fit_sequences(Z_train, starts_train, Z_val, starts_val, val_benign, length, size=64, latent_size=8,
                  epochs=20, batch_size=1024, seed=0):
    """Même recette que fit_autoencoder : trafic normal, Adam, et on garde l'époque où l'erreur
    sur le benign de val (lignes `val_benign`) est la plus basse.
    Renvoie (meilleur modèle, historique, meilleure époque, durée en secondes)."""
    torch.manual_seed(seed)
    model = SequenceTransformer(Z_train.shape[1], length, size, latent_size).to(Z_train.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, fused=True)   # fused : même calcul, plus rapide
    loss_function = nn.MSELoss()

    history = []
    best_loss = float("inf")
    start = time.perf_counter()
    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        # On mélange l'ordre des séquences, jamais l'ordre des flux dans une séquence
        order = torch.randperm(len(Z_train), device=Z_train.device)
        for batch in order.split(batch_size):
            sequences, padding = make_sequences(Z_train, starts_train, batch, length)
            optimizer.zero_grad()
            loss = loss_function(predict(model, sequences, padding), sequences[:, -1])
            loss.backward()
            optimizer.step()
            total_loss += loss.detach() * len(batch)
        train_loss = float(total_loss) / len(Z_train)

        val_loss = float(sequence_error(model, Z_val, starts_val, length, val_benign).mean())
        history.append({"époque": epoch, "perte train": train_loss, "perte val": val_loss})
        if val_loss < best_loss:
            best_loss = val_loss
            best_state = copy.deepcopy(model.state_dict())
            best_epoch = epoch

    duration = time.perf_counter() - start
    model.load_state_dict(best_state)
    return model, pd.DataFrame(history), best_epoch, duration


# ---------- 4. Entraînements enregistrés un par un ----------

def column_sets(features):
    """Les 3 listes de colonnes comparées."""
    with_extras = features + EXTRA_COLS
    without_windows = []
    for col in with_extras:
        if col not in WINDOW_COLS:
            without_windows.append(col)
    return {"pipeline": features, "plus": with_extras, "sans fenêtres": without_windows}


def fit_scaler(train, columns):
    """Moyenne et écart-type du trafic normal de train, après le log signé (comme le notebook 04)."""
    return StandardScaler().fit(signed_log(train[columns].to_numpy(np.float32)))


def scale(table, columns, scaler):
    return scaler.transform(signed_log(table[columns].to_numpy(np.float32))).astype(np.float32)


def run_name(kind, columns, seed, **settings):
    """Nom de fichier d'un entraînement, par exemple « ae_plus_latent_size8_epochs20_graine0 »."""
    name = kind + "_" + columns.replace(" ", "-")
    for key, value in settings.items():
        name += "_" + key + str(value)
    return name + "_graine" + str(seed)


def train_or_load(kind, columns, seed, train, val, features, **settings):
    """Entraîne un modèle et l'enregistre dans models/04d/. S'il existe déjà, le relit seulement.
    kind : "ae" (autoencodeur, processeur) ou "tr" (Transformer, carte graphique)."""
    folder = MODELS / "04d"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (run_name(kind, columns, seed, **settings) + ".joblib")
    if path.exists():
        return joblib.load(path)

    names = column_sets(features)[columns]
    scaler = fit_scaler(train, names)
    Z_train = scale(train, names, scaler)
    Z_val = scale(val, names, scaler)
    is_benign = (val[LABEL] == BENIGN).to_numpy()
    if kind == "ae":
        model, history, epoch, duration = fit_autoencoder(Z_train, Z_val[is_benign], seed=seed, **settings)
    else:
        model, history, epoch, duration = fit_sequences(
            torch.tensor(Z_train, device=DEVICE), torch.tensor(first_positions(train), device=DEVICE),
            torch.tensor(Z_val, device=DEVICE), torch.tensor(first_positions(val), device=DEVICE),
            torch.tensor(np.flatnonzero(is_benign), device=DEVICE), seed=seed, **settings)
    run = {"kind": kind, "columns": columns, "names": names, "seed": seed, "settings": settings,
           "model": model.cpu(), "scaler": scaler, "history": history, "best_epoch": epoch, "duration": duration,
           "n_params": sum(p.numel() for p in model.parameters())}
    joblib.dump(run, path)
    return run


def score_run(run, table):
    """Score d'anomalie de chaque flux de `table`, avec un modèle enregistré."""
    Z = scale(table, run["names"], run["scaler"])
    if run["kind"] == "ae":
        return reconstruction_error(run["model"], Z)
    model = run["model"].to(DEVICE)
    starts = torch.tensor(first_positions(table), device=DEVICE)
    return sequence_error(model, torch.tensor(Z, device=DEVICE), starts, run["settings"]["length"])


def attacks_in_history(table, length):
    """Pour chaque flux : combien d'attaques parmi les flux précédents que le modèle peut voir ?"""
    is_attack = (table[LABEL] != BENIGN).to_numpy().astype(int)
    before = np.concatenate([[0], np.cumsum(is_attack)])     # before[i] = attaques avant la ligne i
    rows = np.arange(len(table))
    first_seen = np.maximum(rows - (length - 1), first_positions(table))
    return before[rows] - before[first_seen]


# ---------- 5. Décision ----------

def compare(reference, candidate, attack_classes, clear_loss):
    """Règle fixée d'avance. reference et candidate : une ligne par graine, mesurée sur val,
    avec la colonne "rappel moyen" et une colonne par attaque."""
    old = reference["rappel moyen"]
    new = candidate["rappel moyen"]
    gain = new.mean() - old.mean()
    variation = max(old.max() - old.min(), new.max() - new.min())

    lost_classes = []
    for name in attack_classes:
        if candidate[name].mean() < reference[name].mean() - clear_loss:
            lost_classes.append(name)

    # Plafond : même un score parfait (1) ne dépasserait pas la variation entre graines
    ceiling = bool(1 - old.mean() <= variation)
    better = bool(gain > variation and len(lost_classes) == 0)
    return {"gain": float(gain), "variation": float(variation), "attaques_perdues": lost_classes,
            "val_trop_proche_du_maximum": ceiling, "meilleur": better}
