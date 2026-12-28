"""Tests de l'interface et de ses règles. Aucun appel au LLM, aucun accès au vrai journal des décisions.

Lancer depuis la racine du projet : python -m unittest discover -s tests -v
Il faut avoir préparé data/app/rejeu.json avant (prepare_replay.py).
"""
import copy
import json
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from streamlit.testing.v1 import AppTest

from isocrates.app import logic
from isocrates.app.logic import ACTION, APPROVED, CHECK, CONCLUSION, CONFIRMS, DENIES, NOT_DONE, REJECTED, SUSPENDED

INTERFACE = str(ROOT / "src" / "isocrates" / "app" / "interface.py")
REAL_JOURNAL = logic.JOURNAL_FILE
REAL_REPLAY = logic.REPLAY_FILE
SPENDING = ROOT / "eval" / "depenses_llm.json"

connections = []   # adresses hors de cet ordinateur que les tests ont essayé de joindre
real_connect = socket.socket.connect


def watched_connect(self, address):
    """Note et refuse toute connexion vers l'extérieur."""
    if self.family in [socket.AF_INET, socket.AF_INET6] and address[0] not in ["127.0.0.1", "::1", "localhost"]:
        connections.append(address)
        raise OSError("connexion interdite pendant les tests")
    return real_connect(self, address)


def file_content(path):
    """Contenu d'un fichier, ou None s'il n'existe pas."""
    if path.exists():
        return path.read_bytes()
    return None


class InterfaceTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.spending = file_content(SPENDING)
        cls.real_journal = file_content(REAL_JOURNAL)
        cls.incidents = {}
        for incident in logic.load_replay()["incidents"]:
            cls.incidents[incident["id"]] = incident
        socket.socket.connect = watched_connect

    @classmethod
    def tearDownClass(cls):
        socket.socket.connect = real_connect
        assert connections == [], connections
        assert file_content(SPENDING) == cls.spending             # dépenses inchangées
        assert file_content(REAL_JOURNAL) == cls.real_journal     # vrai journal jamais touché

    def setUp(self):
        """Chaque test a son propre journal, dans un dossier temporaire."""
        self.folder = tempfile.TemporaryDirectory()
        logic.JOURNAL_FILE = Path(self.folder.name) / "decisions.jsonl"

    def tearDown(self):
        logic.JOURNAL_FILE = REAL_JOURNAL
        logic.REPLAY_FILE = REAL_REPLAY
        self.folder.cleanup()

    # ---------- Outils des tests ----------
    def open_app(self, incident_id=None, filter_name=logic.ALL):
        """Démarre l'interface et ouvre un incident."""
        app = AppTest.from_file(INTERFACE, default_timeout=30).run()
        app.radio(key="filtre").set_value(filter_name).run()
        if incident_id is not None:
            app.selectbox(key="incident_choisi").set_value(self.incidents[incident_id]["numero"]).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def first(self, incident, kind, braking=False):
        """Clé du premier élément de ce genre."""
        for element in incident["elements"]:
            if element["genre"] == kind and element["freine"] == braking:
                return element["cle"]
        self.fail("élément absent de " + incident["id"])

    def choice(self, incident, key):
        """Choix en cours, relu depuis le fichier comme après un redémarrage."""
        rows, _ = logic.read_journal()
        return logic.compute_state(incident, rows)["choix"].get(key)

    def page_text(self, app):
        """Tous les textes de la page."""
        texts = []
        for group in [app.text, app.markdown, app.warning, app.error, app.info, app.caption, app.success]:
            for item in group:
                texts.append(str(item.value))
        return "\n".join(texts)

    # ---------- Affichage ----------
    def test_each_kind_of_incident(self):
        """Un incident de chaque sorte (décision, technique connue ou non, RF, note du code) s'affiche."""
        examples = {}
        for incident in self.incidents.values():
            report = incident["rapport"]
            known = report["technique"] is not None and report["technique"]["id"] is not None
            kind = (report["decision"], known, incident["rf"]["etiquette"] == "inconnu", incident["note_du_code"])
            examples[kind] = incident["id"]
        self.assertGreaterEqual(len(examples), 6)
        app = self.open_app()
        for incident_id in examples.values():
            app.selectbox(key="incident_choisi").set_value(self.incidents[incident_id]["numero"]).run()
            self.assertEqual(len(app.exception), 0)
            text = self.page_text(app)
            numbers = logic.neutral_numbers(self.incidents.values())
            self.assertIn(logic.hide_ids(self.incidents[incident_id]["rapport"]["resume"], numbers), text)
            self.assertIn("NON VÉRIFIÉE", text)
            self.assertIn("Aucune action n'est exécutée par le système", text)
            self.assertIn("Ce n'est pas une vraie journée complète", text)

    def test_failure_and_html_are_plain_text(self):
        """Panne simulée, et texte du LLM qui contient du HTML : tout reste du texte simple."""
        replay = logic.load_replay()
        bad = copy.deepcopy(replay)
        bad["incidents"][0]["rapport"]["pannes"] = ["Rapport : APIConnectionError"]
        bad["incidents"][0]["rapport"]["resume"] = "<script>alert(1)</script> ![x](http://exemple.test/x.png)"
        logic.REPLAY_FILE = Path(self.folder.name) / "rejeu.json"
        logic.REPLAY_FILE.write_text(json.dumps(bad), encoding="utf-8")
        app = self.open_app(bad["incidents"][0]["id"])
        self.assertIn("Panne pendant l'analyse", " ".join([item.value for item in app.error]))
        self.assertIn(bad["incidents"][0]["rapport"]["resume"], [item.value for item in app.text])
        for item in app.markdown:
            self.assertNotIn("<script>", item.value)
            self.assertFalse(item.allow_html)

    def test_no_true_label(self):
        """La vraie étiquette n'est pas dans le fichier de rejeu."""
        content = REAL_REPLAY.read_text(encoding="utf-8").lower()
        for word in ["benign", "verite", "vérité", "vraie", "truth", "label"]:
            self.assertNotIn(word, content)

    def test_llm_client_never_loaded(self):
        """L'interface démarre sans charger le client du LLM. Processus séparé : les autres tests peuvent le charger."""
        code = ("import sys; from streamlit.testing.v1 import AppTest; "
                "app = AppTest.from_file(sys.argv[1], default_timeout=30).run(); "
                "assert len(app.exception) == 0 and len(app.selectbox) == 1; "
                "assert 'anthropic' not in sys.modules and 'dotenv' not in sys.modules")
        result = subprocess.run([sys.executable, "-c", code, INTERFACE], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-500:])

    def test_missing_replay(self):
        logic.REPLAY_FILE = Path(self.folder.name) / "absent.json"
        app = AppTest.from_file(INTERFACE, default_timeout=30).run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("prepare_replay.py", app.error[0].value)

    def test_replay_mode(self):
        """Les incidents arrivent un par un, dans l'ordre de leur heure."""
        starts = [incident["debut_us"] for incident in self.incidents.values()]
        self.assertEqual(starts, sorted(starts))
        app = self.open_app()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 67)
        app.toggle(key="mode_rejeu").set_value(True).run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 1)
        app.button(key="suivant").click().run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 2)
        app.slider(key="arrives").set_value(67).run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 67)
        self.assertTrue(app.button(key="suivant").disabled)

    # ---------- Contenu préparé ----------
    def test_added_elements(self):
        """Règles du code : vérifications générales, action conditionnelle, rien pour heartbleed."""
        for incident in self.incidents.values():
            decision = incident["rapport"]["decision"]
            checks = [e for e in incident["elements"] if e["genre"] == CHECK]
            braking = [e for e in incident["elements"] if e["freine"]]
            if decision == "attaque":
                self.assertGreater(len(checks), 0)
            for element in incident["elements"]:
                if element["a_confirmer"]:   # sinon l'action ne pourrait jamais être approuvée
                    self.assertGreater(len(checks), 0)
            if decision == "incertain":
                known = incident["rapport"]["technique"]["id"] is not None
                expected = known and incident["rf"]["etiquette"] != "inconnu"
                self.assertEqual(len(braking), int(expected), incident["id"])
                for element in braking:
                    self.assertEqual(element["origine"], logic.BY_CODE)
                    self.assertIn("Possible seulement si la vérification confirme", element["explication"])
        heartbleed = self.incidents["incident_42"]
        self.assertIn("n'ajoute aucune action qui freine", heartbleed["note_du_code"])

    # ---------- « À confirmer avant » ----------
    def test_refused_without_confirmation(self):
        """Pour chaque action à confirmer des 67 incidents, l'appel direct est refusé et rien n'est écrit."""
        n_tested = 0
        for incident in self.incidents.values():
            for element in incident["elements"]:
                if element["a_confirmer"]:
                    n_tested += 1
                    with self.assertRaises(logic.DecisionRefused):
                        logic.record_decision(incident, ACTION, element["cle"], APPROVED)
        self.assertGreater(n_tested, 0)
        self.assertFalse(logic.JOURNAL_FILE.exists())

        incident = self.incidents["incident_35"]
        key = self.first(incident, ACTION, braking=True)
        for result in [DENIES, NOT_DONE]:   # une vérification faite, mais qui ne confirme pas, ne suffit pas
            logic.record_decision(incident, CHECK, self.first(incident, CHECK), result)
            with self.assertRaises(logic.DecisionRefused):
                logic.record_decision(incident, ACTION, key, APPROVED)
        # la confirmation d'un autre incident ne compte pas
        other = self.incidents["incident_18"]
        logic.record_decision(other, CHECK, self.first(other, CHECK), CONFIRMS)
        with self.assertRaises(logic.DecisionRefused):
            logic.record_decision(incident, ACTION, key, APPROVED)
        logic.record_decision(incident, ACTION, key, REJECTED)   # rejeter est toujours possible

    def test_invalid_decisions(self):
        """Clé inconnue, mauvais genre ou choix inconnu : refusé, rien n'est écrit."""
        incident = self.incidents["incident_35"]
        check = self.first(incident, CHECK)
        for kind, key, choice in [(ACTION, "E99", APPROVED), (ACTION, check, APPROVED), (CHECK, check, APPROVED),
                                  (CONCLUSION, "", "peut-être"), ("autre", check, CONFIRMS)]:
            with self.assertRaises(logic.DecisionRefused):
                logic.record_decision(incident, kind, key, choice)
        self.assertFalse(logic.JOURNAL_FILE.exists())

    def test_confirm_approve_then_deny_on_screen(self):
        """Parcours complet avec les boutons : bloqué, confirmé, approuvé, puis suspendu."""
        incident = self.incidents["incident_35"]
        check = self.first(incident, CHECK)
        action = self.first(incident, ACTION, braking=True)
        number = incident["numero"]
        approve = "approuver_" + number + "_" + action
        app = self.open_app("incident_35")
        self.assertTrue(app.button(key=approve).disabled)

        app.radio(key="resultat_" + number + "_" + check + "_0").set_value(CONFIRMS)
        app.button(key="enregistrer_" + number + "_" + check).click().run()
        self.assertFalse(app.button(key=approve).disabled)
        app.text_input(key="commentaire_" + number + "_" + action + "_0").set_value("vu dans les journaux")
        app.button(key=approve).click().run()
        self.assertEqual(self.choice(incident, action), APPROVED)
        rows, _ = logic.read_journal()
        self.assertEqual(rows[-1]["commentaire"], "vu dans les journaux")

        app.radio(key="resultat_" + number + "_" + check + "_1").set_value(DENIES)
        app.button(key="enregistrer_" + number + "_" + check).click().run()
        self.assertEqual(self.choice(incident, action), SUSPENDED)
        self.assertTrue(app.button(key=approve).disabled)
        self.assertIn("Approbation suspendue", self.page_text(app))
        self.assertEqual(len(app.exception), 0)

        # confirmer de nouveau ne rend pas l'approbation : il faut approuver une deuxième fois
        logic.record_decision(incident, CHECK, check, CONFIRMS)
        self.assertEqual(self.choice(incident, action), SUSPENDED)
        logic.record_decision(incident, ACTION, action, APPROVED)
        self.assertEqual(self.choice(incident, action), APPROVED)

    def test_false_alert_blocks_and_suspends(self):
        """Conclusion « fausse alerte » : approbation suspendue, nouvelle approbation refusée, puis à redonner."""
        incident = self.incidents["incident_35"]
        number = incident["numero"]
        check = self.first(incident, CHECK)
        action = self.first(incident, ACTION, braking=True)
        logic.record_decision(incident, CHECK, check, CONFIRMS)
        logic.record_decision(incident, ACTION, action, APPROVED)

        app = self.open_app("incident_35")
        app.radio(key="conclusion_" + number + "__0").set_value(logic.FALSE_ALERT)
        app.button(key="conclure_" + number).click().run()
        self.assertEqual(self.choice(incident, action), SUSPENDED)
        self.assertTrue(app.button(key="approuver_" + number + "_" + action).disabled)
        self.assertIn("Approbation suspendue", self.page_text(app))
        self.assertIn("l'incident est conclu « fausse alerte »", self.page_text(app))

        # l'appel direct est refusé aussi, même si la vérification est confirmée une deuxième fois
        logic.record_decision(incident, CHECK, check, CONFIRMS)
        before = logic.JOURNAL_FILE.read_bytes()
        with self.assertRaises(logic.DecisionRefused) as refusal:
            logic.record_decision(incident, ACTION, action, APPROVED)
        self.assertIn("fausse alerte", str(refusal.exception))
        self.assertEqual(logic.JOURNAL_FILE.read_bytes(), before)

        # changer la conclusion ne rend pas l'approbation, quelle que soit la nouvelle conclusion
        for conclusion in ["à surveiller", "attaque"]:
            logic.record_decision(incident, CONCLUSION, "", conclusion)
            self.assertEqual(self.choice(incident, action), SUSPENDED)
        logic.record_decision(incident, ACTION, action, APPROVED)
        self.assertEqual(self.choice(incident, action), APPROVED)

    def test_false_alert_keeps_free_actions(self):
        """Conclusion « fausse alerte » : une observation reste possible, et rejeter aussi."""
        incident = self.incidents["incident_35"]
        logic.record_decision(incident, CONCLUSION, "", logic.FALSE_ALERT)
        observation = self.first(incident, ACTION)
        logic.record_decision(incident, ACTION, observation, APPROVED)
        self.assertEqual(self.choice(incident, observation), APPROVED)
        logic.record_decision(incident, ACTION, self.first(incident, ACTION, braking=True), REJECTED)

    def test_change_without_braking_needs_confirmation(self):
        """Double authentification (D3-MFA, incident_45) : à confirmer, sans dire qu'elle freine."""
        incident = self.incidents["incident_45"]
        mfa = None
        for element in incident["elements"]:
            if element["id"] == "D3-MFA":
                mfa = element
        self.assertTrue(mfa["a_confirmer"])
        self.assertFalse(mfa["freine"])
        with self.assertRaises(logic.DecisionRefused):
            logic.record_decision(incident, ACTION, mfa["cle"], APPROVED)
        app = self.open_app("incident_45")
        self.assertTrue(app.button(key="approuver_" + incident["numero"] + "_" + mfa["cle"]).disabled)
        self.assertIn("change le système, mais elle ne freine pas", self.page_text(app))
        logic.record_decision(incident, CHECK, self.first(incident, CHECK), CONFIRMS)
        logic.record_decision(incident, ACTION, mfa["cle"], APPROVED)
        self.assertEqual(self.choice(incident, mfa["cle"]), APPROVED)

        # dans tout le rejeu : ce qui freine est toujours à confirmer, une vérification jamais
        for other in self.incidents.values():
            for element in other["elements"]:
                if element["freine"]:
                    self.assertTrue(element["a_confirmer"])
                if element["genre"] == CHECK:
                    self.assertFalse(element["a_confirmer"])

    def test_discarded_alerts_have_checks(self):
        """Chaque fausse alerte écartée a deux vérifications, ajoutées par le code et affichées comme telles."""
        discarded = []
        for incident in self.incidents.values():
            if incident["rapport"]["decision"] == "fausse_alerte":
                discarded.append(incident["id"])
                self.assertEqual(len(incident["elements"]), 2)
                for element in incident["elements"]:
                    self.assertEqual(element["genre"], CHECK)
                    self.assertEqual(element["origine"], logic.BY_CODE)
        self.assertGreater(len(discarded), 0)
        app = self.open_app(discarded[0], logic.DISCARDED)
        captions = [item.value for item in app.caption]
        self.assertEqual(captions.count("Ajoutée par le code de l'interface, pas par les agents."), 2)

    # ---------- Numéros neutres ----------
    def test_original_ids_never_shown(self):
        """Les 67 pages : aucun identifiant d'origine, ni dans les rapports, ni dans la liste, ni dans l'historique."""
        numbers = [incident["numero"] for incident in self.incidents.values()]
        self.assertEqual(numbers, ["cas_" + str(n).zfill(2) for n in range(1, 68)])   # ordre d'arrivée
        incident = self.incidents["incident_101"]
        logic.record_decision(incident, CONCLUSION, "", "à surveiller", "comme incident_102")
        rows, _ = logic.read_journal()
        self.assertEqual(rows[0]["incident"], "incident_101")   # l'identifiant d'origine reste dans le journal
        logic.append_row({**rows[0], "incident": "incident_999"})   # décision d'un incident absent du rejeu

        app = self.open_app()
        app.toggle(key="mode_rejeu").set_value(True).run()
        app.slider(key="arrives").set_value(67).run()
        for number in numbers:
            app.selectbox(key="incident_choisi").set_value(number).run()
            self.assertEqual(len(app.exception), 0)
            app.checkbox(key="historique_incident").set_value(False).run()
            # l'arbre complet de la page : textes, tableaux, choix possibles et clés des boutons
            page = str(app.main) + str(app.sidebar) + self.page_text(app)
            for table in app.dataframe:
                page = page + table.value.to_csv()
            self.assertIn(number, page)
            self.assertIsNone(re.search(r"incident_\d", page), number)
        self.assertEqual(list(app.dataframe[1].value["incident"]), ["cas inconnu", incident["numero"]])

        # message affiché après un clic
        app.radio(key="conclusion_" + number + "__0").set_value("attaque")
        app.button(key="conclure_" + number).click().run()
        self.assertEqual(app.success[0].value, "Enregistré pour " + number + " : attaque")

    # ---------- Journal ----------
    def test_change_of_mind_and_restart(self):
        """Changer d'avis garde les deux lignes, et une nouvelle session retrouve les décisions."""
        incident = self.incidents["incident_35"]
        action = self.first(incident, ACTION)
        logic.record_decision(incident, ACTION, action, APPROVED, "d'accord")
        before = logic.JOURNAL_FILE.read_bytes()
        logic.record_decision(incident, ACTION, action, REJECTED, "finalement non")
        self.assertTrue(logic.JOURNAL_FILE.read_bytes().startswith(before))   # première ligne intacte
        rows, _ = logic.read_journal()
        self.assertEqual([row["choix"] for row in rows], [APPROVED, REJECTED])
        logic.record_decision(incident, CONCLUSION, "", "à surveiller")

        app = self.open_app("incident_35", logic.DONE)   # nouvelle session = redémarrage
        self.assertIn("Décision enregistrée : " + REJECTED, self.page_text(app))
        self.assertIn("Conclusion enregistrée : à surveiller", self.page_text(app))
        self.assertEqual(len(app.dataframe[1].value), 3)   # l'historique montre les 3 lignes

    def test_damaged_lines(self):
        """Des lignes abîmées, dont une coupée à la fin : l'interface démarre, le reste est gardé."""
        incident = self.incidents["incident_35"]
        logic.record_decision(incident, CONCLUSION, "", "attaque")
        with open(logic.JOURNAL_FILE, "ab") as f:
            f.write(b'\xff\xfe pas du JSON\n[1, 2]\n{"heure": "x"}\n{"heure": "2026-12-28T1')
        logic.record_decision(incident, CONCLUSION, "", "fausse alerte")   # ne doit pas être collée à la ligne coupée
        rows, n_damaged = logic.read_journal()
        self.assertEqual(len(rows), 2)
        self.assertEqual(n_damaged, 4)
        app = self.open_app("incident_35")
        self.assertIn("4 ligne(s) abîmée(s)", self.page_text(app))
        self.assertIn("Conclusion enregistrée : fausse alerte", self.page_text(app))

    def test_replay_changed(self):
        """Si le texte d'une action change dans le rejeu, l'ancienne approbation ne s'applique plus."""
        incident = copy.deepcopy(self.incidents["incident_35"])
        action = self.first(incident, ACTION)
        logic.record_decision(incident, ACTION, action, APPROVED)
        logic.find_element(incident, action)["explication"] = "Autre texte."
        self.assertIsNone(self.choice(incident, action))

    # ---------- Filtres ----------
    def test_filters(self):
        """À lire + écartées = 67. Une conclusion fait passer l'incident dans « Traités »."""
        app = self.open_app("incident_35", logic.TO_READ)
        n_to_read = len(app.selectbox(key="incident_choisi").options)
        number = self.incidents["incident_35"]["numero"]
        app.radio(key="conclusion_" + number + "__0").set_value("attaque")
        app.button(key="conclure_" + number).click().run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), n_to_read - 1)
        app.radio(key="filtre").set_value(logic.DONE).run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 1)
        app.radio(key="filtre").set_value(logic.DISCARDED).run()
        self.assertEqual(len(app.selectbox(key="incident_choisi").options), 67 - n_to_read)
        self.assertEqual(len(app.exception), 0)

    def test_priority_order(self):
        app = self.open_app(filter_name=logic.TO_READ)
        ranks = list(app.dataframe[0].value["rang"])
        self.assertEqual(ranks, sorted(ranks))


if __name__ == "__main__":
    unittest.main()
