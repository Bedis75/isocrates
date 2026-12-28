"""Tests des répétitions (notebook 09), sans API : verrou, limite de dépense, vote."""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from isocrates.agents import llm
from isocrates.agents.repeat import SpendingGuard, cautious, repetition_dir, vote

F, A, I = "fausse_alerte", "attaque", "incertain"


class TestRepeat(unittest.TestCase):

    def setUp(self):
        """Le total du projet est remplacé par un fichier temporaire : le vrai fichier n'est jamais touché."""
        self.folder = tempfile.TemporaryDirectory()
        self.old_file = llm.SPENDING_FILE
        llm.SPENDING_FILE = Path(self.folder.name) / "depenses.json"
        with open(llm.SPENDING_FILE, "w", encoding="utf-8") as f:
            json.dump({"total_dollars": 1.0, "appels": 0, "tokens_entree": 0, "tokens_sortie": 0}, f)

    def tearDown(self):
        llm.SPENDING_FILE = self.old_file
        self.folder.cleanup()

    def test_verrou_aucun_appel_perdu(self):
        old_read = llm.read_spending

        def slow_read():
            """Lecture suivie d'une pause : sans verrou, des appels seraient perdus à coup sûr."""
            spending = old_read()
            time.sleep(0.001)
            return spending

        llm.read_spending = slow_read
        try:
            with SpendingGuard(1.0, 0.65):
                threads = []
                for _ in range(40):
                    threads.append(threading.Thread(target=llm.add_spending, args=(1000, 100)))
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
        finally:
            llm.read_spending = old_read
        self.assertEqual(llm.read_spending()["appels"], 40)
        self.assertAlmostEqual(llm.read_spending()["total_dollars"], 1.0 + 40 * llm.compute_cost(1000, 100))

    def test_arret_avant_la_limite(self):
        with SpendingGuard(1.0, 0.65) as guard:
            llm.check_budget(1000)
            llm.add_spending(6_400_000, 0)   # 0,64 $ : un appel de plus pourrait encore passer
            llm.check_budget(1000)
            with self.assertRaises(llm.BudgetError):
                # Un 2e appel en même temps : la réservation du 1er compte
                guard.reserved["autre"] = guard.reserved.pop(threading.get_ident())
                llm.check_budget(60_000)

    def test_llm_retrouve_ses_fonctions(self):
        before = (llm.check_budget, llm.add_spending, llm.CACHE_DIR)
        with SpendingGuard(1.0, 0.65):
            self.assertNotEqual(llm.check_budget, before[0])
        self.assertEqual((llm.check_budget, llm.add_spending, llm.CACHE_DIR), before)

    def test_dossiers_separes(self):
        """Étiquette visible ou cachée : seule la répétition 1 (cache habituel) est commune."""
        self.assertEqual(repetition_dir(1), repetition_dir(1, hidden=True))
        folders = set()
        for number in range(2, 21):
            folders.add(repetition_dir(number))
            folders.add(repetition_dir(number, hidden=True))
        self.assertEqual(len(folders), 2 * 19)

    def test_limite_sur_toute_l_etape(self):
        """La dépense déjà faite dans l'étape compte : 0,57 $ avant, donc 0,12 $ de plus au maximum."""
        with SpendingGuard(0.43, 0.69) as guard:
            self.assertAlmostEqual(guard.spent(), 0.57)
            llm.check_budget(1000)
            guard.release()
            llm.add_spending(1_170_000, 0)   # 0,117 $ : le pire coût d'un appel (0,004 $) ne passe plus
            with self.assertRaises(llm.BudgetError):
                llm.check_budget(1000)

    def test_vote_et_regle_prudente(self):
        self.assertEqual(vote([F, F, F, A, I]), F)
        self.assertEqual(cautious([F, F, F, A, I]), I)
        self.assertEqual(vote([F, F, A, A, I]), I)   # aucune majorité
        self.assertEqual(cautious([F, F, F]), F)
        self.assertEqual(cautious([A, A, F]), A)


if __name__ == "__main__":
    unittest.main()
