"""Tests du filtre des verbes interdits (agent Réponse v2). Aucun appel au LLM.

Lancer depuis la racine du projet : python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from isocrates.agents.response_agent import default_checks
from isocrates.agents.response_agent_v2 import RF_CHECKS, forbidden_verb

REFUSED = [
    "Bloquer machine_A.",
    "Demander le blocage de machine_A.",
    "Si le doute reste, on bloque machine_A.",
    "Bloquez le port 21.",
    "Mettre en œuvre un filtrage du trafic vers machine_B.",
    "On filtre le port 443.",
    "Mettre machine_A en quarantaine.",
    "Placer la machine en Quarantaine pendant la vérification.",
    "Prévoir l'isolement de machine_A.",
    "On isole machine_A du réseau.",
    "machine_A doit être bloquée.",
]

ACCEPTED = [
    "Chercher une exfiltration de données dans les journaux de machine_B.",
    "Regarder si les échecs isolés viennent du même compte.",
    "Vérifier si une connexion isolée existe dans l'historique.",
    "Compter les paquets déjà bloqués dans les journaux du pare-feu.",
    "Lire le filtre du pare-feu pour comprendre cette connexion.",
    "Identifier le service qui écoute sur le port 444 de machine_B.",
]


class TestForbiddenVerb(unittest.TestCase):

    def test_refused(self):
        for sentence in REFUSED:
            with self.subTest(phrase=sentence):
                self.assertNotEqual(forbidden_verb(sentence), "")

    def test_accepted(self):
        for sentence in ACCEPTED:
            with self.subTest(phrase=sentence):
                self.assertEqual(forbidden_verb(sentence), "")

    def test_sentences_written_in_the_code(self):
        """Les vérifications écrites à l'avance doivent passer le filtre."""
        for sentence in RF_CHECKS.values():
            self.assertEqual(forbidden_verb(sentence), "")
        for check in default_checks():
            self.assertEqual(forbidden_verb(check["explication"]), "")


if __name__ == "__main__":
    unittest.main()
