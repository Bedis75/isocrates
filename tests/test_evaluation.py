"""Tests des calculs du notebook 08, avec des valeurs connues ou calculables à la main."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from isocrates.evaluation import compare_pairs, french, mcnemar_exact, read_numbers, wilson


class TestEvaluation(unittest.TestCase):

    def test_wilson(self):
        low, high = wilson(0, 13)
        self.assertEqual(low, 0)
        # Pour k = 0, la borne haute se calcule à la main : z² / (n + z²)
        self.assertAlmostEqual(high, 1.96 ** 2 / (13 + 1.96 ** 2))
        low, high = wilson(5, 10)   # exemple classique : 23,7 % à 76,3 %
        self.assertAlmostEqual(low, 0.237, places=3)
        self.assertAlmostEqual(high, 0.763, places=3)

    def test_wilson_meme_resultat_que_scipy(self):
        from scipy.stats import binomtest
        for k, n in [(0, 13), (8, 13), (18, 37), (7, 7)]:
            expected = binomtest(k, n).proportion_ci(0.95, method="wilson")
            low, high = wilson(k, n)
            self.assertAlmostEqual(low, expected.low, places=4)
            self.assertAlmostEqual(high, expected.high, places=4)

    def test_mcnemar(self):
        self.assertEqual(mcnemar_exact(0, 0), 1)
        self.assertEqual(mcnemar_exact(3, 3), 1)
        self.assertAlmostEqual(mcnemar_exact(0, 6), 2 / 2 ** 6)   # 6 fois « face » de suite, dans un sens ou l'autre
        self.assertEqual(mcnemar_exact(1, 4), mcnemar_exact(4, 1))

    def test_compare_pairs(self):
        result = compare_pairs({"a": True, "b": True, "c": False}, {"a": True, "b": False, "c": False})
        self.assertEqual((result["seulement 1"], result["seulement 2"]), (1, 0))
        with self.assertRaises(AssertionError):
            compare_pairs({"a": True}, {"b": True})

    def test_texte(self):
        self.assertEqual(french(1234.5, 1), "1 234,5")
        self.assertEqual(read_numbers("18 cas simulés", r"(\d+) cas simulés"), [18])
        with self.assertRaises(ValueError):
            read_numbers("rien", r"(\d+) cas simulés")


if __name__ == "__main__":
    unittest.main()
