"""XGBoost comparé au Random Forest sur les attaques connues (notebook 03b).

À lancer avec l'environnement ~/envs/isocrates-gpu : xgboost n'est pas dans l'environnement conda.
Les règles (grille, critère, décision) sont dans eval/regles_xgboost_vs_rf.json.

Différence entre les deux modèles :
- Random Forest : les arbres sont construits séparément, puis ils votent ;
- XGBoost : les arbres sont construits l'un après l'autre, chacun corrige les erreurs des précédents.
"""
import os
import tempfile
import time

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
from xgboost import XGBClassifier

from isocrates.ml.data import BENIGN
from isocrates.ml.supervised import macro_f1_without

N_JOBS = 10          # 10 cœurs au plus
MAX_TREES = 500
PATIENCE = 30        # arrêt après 30 arbres sans progrès sur val
RARE = "heartbleed"  # 7 flux en train : affichée, mais hors du critère


def to_numbers(y, classes):
    """Remplace chaque nom de classe par son numéro dans `classes` (XGBoost veut des nombres)."""
    numbers = np.zeros(len(y), dtype=np.int64)
    for number, name in enumerate(classes):
        numbers[y == name] = number
    return numbers


def to_names(numbers, classes):
    """Opération inverse : numéros -> noms de classes."""
    return np.array(classes, dtype=object)[numbers]


def fit_xgb(X, y, X_val, y_val, classes, max_depth, learning_rate, min_child_weight, seed=0):
    """Entraîne XGBoost et l'arrête quand la perte sur val ne baisse plus.
    Renvoie (modèle, durée en secondes)."""
    model = XGBClassifier(
        n_estimators=MAX_TREES, early_stopping_rounds=PATIENCE, eval_metric="mlogloss",
        max_depth=max_depth, learning_rate=learning_rate, min_child_weight=min_child_weight,
        subsample=0.8, colsample_bytree=0.8,   # part de hasard : sans elle, la graine n'a aucun effet
        tree_method="hist", n_jobs=N_JOBS, random_state=seed)
    start = time.perf_counter()
    model.fit(X, to_numbers(y, classes), eval_set=[(X_val, to_numbers(y_val, classes))], verbose=False)
    return model, time.perf_counter() - start


def predict_xgb(model, X, classes):
    """Prédit des noms de classes. XGBoost utilise de lui-même le meilleur nombre d'arbres."""
    return to_names(model.predict(X), classes)


def fit_forest(X, y, seed=0, n_estimators=100, max_features="sqrt", min_samples_leaf=1):
    """Random Forest de profondeur 20, sans poids de classe. Les valeurs par défaut sont celles
    du RF gardé. On n'utilise pas fit_rf, qui prend tous les cœurs."""
    model = RandomForestClassifier(n_estimators=n_estimators, max_depth=20, max_features=max_features,
                                   min_samples_leaf=min_samples_leaf, n_jobs=N_JOBS, random_state=seed)
    start = time.perf_counter()
    model.fit(X, y)
    return model, time.perf_counter() - start


def measure_known(y_true, y_pred, classes):
    """Scores sur des attaques connues : macro-F1 sans heartbleed, F1 par classe,
    fausses alertes (benign pris pour une attaque) et attaques manquées (prises pour du benign)."""
    row = {"macro-F1": macro_f1_without(y_true, y_pred, classes, RARE)}
    scores = f1_score(y_true, y_pred, labels=classes, average=None, zero_division=0)
    for name, score in zip(classes, scores):
        row[name] = score
    row["fausses alertes"] = int(((y_true == BENIGN) & (y_pred != BENIGN)).sum())
    row["attaques manquées"] = int(((y_true != BENIGN) & (y_pred == BENIGN)).sum())
    return row


def prediction_time(predict, X, repeats=5):
    """Durée médiane pour prédire X, en secondes."""
    durations = []
    for _ in range(repeats):
        start = time.perf_counter()
        predict(X)
        durations.append(time.perf_counter() - start)
    return float(np.median(durations))


def size_in_mb(model):
    """Taille du modèle enregistré avec joblib (même compression que models/rf.joblib)."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "modele.joblib")
        joblib.dump(model, path, compress=3)
        return os.path.getsize(path) / 1e6


def decide(rf_runs, xgb_runs, classes, clear_loss):
    """Applique la règle fixée d'avance. rf_runs et xgb_runs : une ligne par graine, mesurée sur val."""
    rf = rf_runs["macro-F1"]
    xgb = xgb_runs["macro-F1"]
    gap = xgb.mean() - rf.mean()
    variation = max(rf.max() - rf.min(), xgb.max() - xgb.min())

    lost_classes = []
    for name in classes:
        if name != RARE and xgb_runs[name].mean() < rf_runs[name].mean() - clear_loss:
            lost_classes.append(name)

    better = bool(gap > variation and len(lost_classes) == 0)
    return {"ecart": float(gap), "variation": float(variation), "condition_1": bool(gap > variation),
            "classes_perdues": lost_classes, "condition_2": len(lost_classes) == 0,
            "xgboost_meilleur": better}
