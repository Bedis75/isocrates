"""Tests de la règle « XGBoost est-il meilleur ? » (étape 25).

xgboost n'est pas dans l'environnement conda : ces tests y sont sautés.
Pour les lancer : ~/envs/isocrates-gpu/bin/python -m unittest tests.test_boosting
"""
import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
if HAS_XGBOOST:
    from isocrates.ml.boosting import decide, measure_known, to_names, to_numbers

CLASSES = ["benign", "dos_hulk", "heartbleed"]


def runs(macro, hulk, heartbleed):
    """Faux résultats : une ligne par graine."""
    return pd.DataFrame({"macro-F1": macro, "benign": 1.0, "dos_hulk": hulk, "heartbleed": heartbleed})


@unittest.skipUnless(HAS_XGBOOST, "xgboost n'est pas installé dans cet environnement")
class TestBoosting(unittest.TestCase):
    def test_gain_net(self):
        result = decide(runs([0.90, 0.91], 0.9, 1.0), runs([0.95, 0.96], 0.9, 1.0), CLASSES, 0.01)
        self.assertTrue(result["xgboost_meilleur"])

    def test_egalite_garde_le_rf(self):
        """Un gain plus petit que la variation entre graines ne suffit pas."""
        result = decide(runs([0.90, 0.92], 0.9, 1.0), runs([0.91, 0.93], 0.9, 1.0), CLASSES, 0.01)
        self.assertFalse(result["xgboost_meilleur"])

    def test_perte_sur_une_classe(self):
        result = decide(runs([0.90, 0.91], 0.9, 1.0), runs([0.95, 0.96], 0.8, 1.0), CLASSES, 0.01)
        self.assertEqual(result["classes_perdues"], ["dos_hulk"])
        self.assertFalse(result["xgboost_meilleur"])

    def test_heartbleed_hors_du_critere(self):
        result = decide(runs([0.90, 0.91], 0.9, 1.0), runs([0.95, 0.96], 0.9, 0.0), CLASSES, 0.01)
        self.assertTrue(result["xgboost_meilleur"])

    def test_numeros_et_noms(self):
        y = np.array(["heartbleed", "benign", "dos_hulk"], dtype=object)
        self.assertEqual(list(to_numbers(y, CLASSES)), [2, 0, 1])
        self.assertEqual(list(to_names(to_numbers(y, CLASSES), CLASSES)), list(y))

    def test_fausses_alertes_et_manquees(self):
        y_true = np.array(["benign", "benign", "dos_hulk", "dos_hulk"], dtype=object)
        y_pred = np.array(["benign", "dos_hulk", "dos_hulk", "benign"], dtype=object)
        row = measure_known(y_true, y_pred, CLASSES)
        self.assertEqual((row["fausses alertes"], row["attaques manquées"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
