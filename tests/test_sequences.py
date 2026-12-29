"""Tests du Transformer sur les séquences de flux (étape 26). Petites données inventées, sur processeur."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from isocrates.ml.sequences import (EXTRA_COLS, SequenceTransformer, add_history_columns, attacks_in_history, compare,
                                    first_positions, fit_sequences, make_sequences, sequence_error)

COLUMNS = ["a", "b", "c"] + EXTRA_COLS
LENGTH = 4


def fake_flows():
    """Deux machines, deux jours, 6 flux par machine et par jour, lignes mélangées."""
    rng = np.random.default_rng(0)
    rows = []
    for day in ["jeu", "ven"]:
        for ip in ["10.0.0.1", "10.0.0.2"]:
            for i in range(6):
                rows.append({"day": day, "src_addr": ip, "dst_addr": "srv" + str(i % 2), "timestamp": i * 1e6,
                             "a": rng.normal(), "b": rng.normal(), "c": rng.normal()})
    return pd.DataFrame(rows).sample(frac=1, random_state=0)


def score(flows, model, length=LENGTH):
    """Toute la chaîne : tri, colonnes d'histoire, séquences, score."""
    table = add_history_columns(flows)
    Z = torch.tensor(table[COLUMNS].to_numpy(np.float32))
    starts = torch.tensor(first_positions(table))
    table["score"] = sequence_error(model, Z, starts, length)
    return table.set_index(["day", "src_addr", "timestamp"])["score"].sort_index()


def change(flows, day, ip, second):
    """Modifie fortement un seul flux."""
    flows = flows.copy()
    is_flow = (flows["day"] == day) & (flows["src_addr"] == ip) & (flows["timestamp"] == second * 1e6)
    flows.loc[is_flow, ["a", "b", "c"]] += 50
    flows.loc[is_flow, "dst_addr"] = "autre"
    return flows


class TestSequences(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(0)
        self.flows = fake_flows()
        self.models = [SequenceTransformer(len(COLUMNS), LENGTH, size=16, latent_size=2),
                       SequenceTransformer(len(COLUMNS), LENGTH, size=16, latent_size=0)]

    def test_pas_de_futur(self):
        """Changer le flux n° 3 ne change que son score et ceux d'après, chez la même machine, le même jour."""
        changed_flows = change(self.flows, "jeu", "10.0.0.1", 3)
        for model in self.models:
            before = score(self.flows, model)
            after = score(changed_flows, model)
            for key in before.index:
                day, ip, timestamp = key
                if day == "jeu" and ip == "10.0.0.1" and timestamp >= 3e6:
                    self.assertGreater(abs(before[key] - after[key]), 1e-6)   # l'histoire est bien lue
                else:
                    self.assertAlmostEqual(before[key], after[key], places=5)

    def test_histoire_limitee_a_la_longueur(self):
        """Avec 4 flux au plus, le flux n° 5 ne voit pas le flux n° 1 (il voit 2, 3, 4 et 5)."""
        changed_flows = change(self.flows, "jeu", "10.0.0.1", 1)
        key = ("jeu", "10.0.0.1", 5e6)
        for model in self.models:
            self.assertAlmostEqual(score(self.flows, model)[key], score(changed_flows, model)[key], places=5)

    def test_sans_histoire(self):
        """Longueur 1 : les valeurs du flux précédent ne changent rien."""
        flows = self.flows
        changed_flows = flows.copy()
        is_flow = (flows["day"] == "jeu") & (flows["src_addr"] == "10.0.0.1") & (flows["timestamp"] == 3e6)
        changed_flows.loc[is_flow, ["a", "b", "c"]] += 50
        model = SequenceTransformer(len(COLUMNS), 1, size=16, latent_size=2)
        key = ("jeu", "10.0.0.1", 4e6)
        self.assertAlmostEqual(score(flows, model, 1)[key], score(changed_flows, model, 1)[key], places=5)

    def test_remplissage_masque(self):
        """Ce qui est écrit dans les places vides n'a aucun effet."""
        Z = torch.randn(3, len(COLUMNS))
        starts = torch.zeros(3, dtype=torch.long)
        sequences, padding = make_sequences(Z, starts, torch.tensor([1]), LENGTH)
        self.assertEqual(padding[0].tolist(), [True, True, False, False])
        noisy = sequences.clone()
        noisy[padding] = 99
        for model in self.models:
            model.eval()
            self.assertTrue(torch.allclose(model(sequences, padding), model(noisy, padding), atol=1e-5))

    def test_flux_courant_cache(self):
        """Mode prédiction : la reconstruction ne dépend pas du flux courant."""
        Z = torch.randn(4, len(COLUMNS))
        sequences, padding = make_sequences(Z, torch.zeros(4, dtype=torch.long), torch.tensor([3]), LENGTH)
        other = sequences.clone()
        other[:, -1] += 10
        model = self.models[1].eval()
        self.assertTrue(torch.allclose(model(sequences, padding), model(other, padding)))

    def test_colonnes_ajoutees(self):
        table = add_history_columns(self.flows)
        self.assertEqual(table["rank"].tolist(), [0, 1, 2, 3, 4, 5] * 4)
        self.assertEqual(table["seconds_since_previous"].tolist(), [0, 1, 1, 1, 1, 1] * 4)
        self.assertEqual(table["same_dst_as_previous"].sum(), 0)   # srv0, srv1, srv0... alternent

    def test_attaques_dans_l_histoire(self):
        flows = self.flows.copy()
        is_attack = (flows["src_addr"] == "10.0.0.1") & (flows["day"] == "jeu") & (flows["timestamp"] == 1e6)
        flows["label"] = np.where(is_attack, "bot", "benign")
        table = add_history_columns(flows)
        counts = attacks_in_history(table, 3)       # 2 flux précédents au plus
        self.assertEqual(counts.tolist(), [0, 0, 1, 1, 0, 0] + [0] * 18)

    def test_entrainement_apprend(self):
        """Le deuxième flux copie le premier : avec l'histoire, l'erreur devient bien plus petite."""
        pairs = torch.randn(400, 1).repeat_interleave(2, dim=0).repeat(1, 3)
        starts = torch.arange(800) // 2 * 2
        second = torch.arange(1, 800, 2)
        losses = []
        for length in [1, 2]:
            model, _, _, _ = fit_sequences(pairs, starts, pairs, starts, second, length, size=16, latent_size=0,
                                           epochs=15, batch_size=64)
            losses.append(sequence_error(model, pairs, starts, length, second).mean())
        self.assertLess(losses[1], losses[0] / 3)


def runs(recall, web):
    return pd.DataFrame({"rappel moyen": recall, "dos": web})


class TestDecision(unittest.TestCase):
    def test_gain_net(self):
        self.assertTrue(compare(runs([0.5, 0.52], 0.5), runs([0.8, 0.82], 0.8), ["dos"], 0.05)["meilleur"])

    def test_gain_plus_petit_que_la_variation(self):
        self.assertFalse(compare(runs([0.5, 0.7], 0.5), runs([0.6, 0.8], 0.8), ["dos"], 0.05)["meilleur"])

    def test_perte_sur_une_attaque(self):
        result = compare(runs([0.5, 0.52], 0.9), runs([0.8, 0.82], 0.8), ["dos"], 0.05)
        self.assertEqual(result["attaques_perdues"], ["dos"])
        self.assertFalse(result["meilleur"])

    def test_plafond(self):
        result = compare(runs([0.85, 0.97], 0.9), runs([1.0, 1.0], 1.0), ["dos"], 0.05)
        self.assertTrue(result["val_trop_proche_du_maximum"])
        self.assertFalse(result["meilleur"])


if __name__ == "__main__":
    unittest.main()
