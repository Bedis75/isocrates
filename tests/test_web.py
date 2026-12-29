"""Tests de l'interface web (serveur FastAPI). Le LLM est toujours un faux : 0 $, aucune connexion, aucun vrai fichier écrit.

Lancer depuis la racine du projet : python -m unittest tests.test_web -v
"""
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from isocrates.agents import llm
from isocrates.app import assistant, assistant_tools, logic
from isocrates.web import server, view
from tests.test_assistant import FakeClient, answer

STATIC = ROOT / "src" / "isocrates" / "web" / "static"
SITE = "http://localhost:8600"
IP = r"\d{1,3}(?:\.\d{1,3}){3}"


class WebTest(unittest.TestCase):

    def setUp(self):
        """Journal, cache et dépenses dans un dossier temporaire. Le serveur repart de zéro."""
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.journal = folder / "decisions_fictives_test.jsonl"
        for target, name, value in [(llm, "CACHE_DIR", folder / "cache"), (llm, "SPENDING_FILE", folder / "depenses.json"),
                                    (logic, "JOURNAL_FILE", self.journal)]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.old_client = dict(llm._client)
        self.real_journal = logic.REAL_JOURNAL_FILE.read_bytes() if logic.REAL_JOURNAL_FILE.exists() else None
        server.session.update({"arrives": None, "echanges": []})
        self.web = TestClient(server.app, base_url=SITE, headers={"Origin": SITE}, raise_server_exceptions=False)
        self.incidents = logic.load_replay()["incidents"]

    def tearDown(self):
        llm._client.clear()
        llm._client.update(self.old_client)
        now = logic.REAL_JOURNAL_FILE.read_bytes() if logic.REAL_JOURNAL_FILE.exists() else None
        self.assertEqual(now, self.real_journal)
        self.folder.cleanup()

    # ---------- Outils des tests ----------
    def fake(self, *script):
        client = FakeClient(script)
        llm._client["client"] = client
        return client

    def case(self, number, **params):
        return self.web.get("/api/cas/" + number, params=params).json()

    def decide(self, number, kind, key, choice, version=None, comment=""):
        if version is None:
            version = self.case(number)["version"]
        return self.web.post("/api/decisions", json={"cas": number, "genre": kind, "cle": key, "choix": choice,
                                                     "commentaire": comment, "version": version})

    def element(self, case, key):
        return [e for e in case["elements"] if e["cle"] == key][0]

    # ---------- Verrou ----------
    def test_lock_is_on_the_server(self):
        """Toutes les actions à confirmer : bouton verrouillé avec sa raison, et demande directe refusée."""
        n_tested = 0
        for incident in self.incidents:
            for element in incident["elements"]:
                if element["a_confirmer"]:
                    n_tested += 1
                    shown = self.element(self.case(incident["numero"]), element["cle"])
                    self.assertIn("vérification", shown["verrou"])
                    self.assertTrue(shown["boutons"][0]["verrouille"])
                    reply = self.decide(incident["numero"], logic.ACTION, element["cle"], logic.APPROVED)
                    self.assertEqual(reply.status_code, 403)
        self.assertGreater(n_tested, 0)
        self.assertFalse(self.journal.exists())

    def test_confirm_approve_suspend(self):
        """Confirmer, approuver, puis ne plus confirmer : l'approbation devient « suspendue » et cela se voit."""
        self.assertEqual(self.decide("cas_47", logic.CHECK, "E4", logic.CONFIRMS, comment=" vu ").status_code, 200)
        reply = self.decide("cas_47", logic.ACTION, "E1", logic.APPROVED).json()
        self.assertEqual(self.element(reply, "E1")["etat"], logic.APPROVED)
        reply = self.decide("cas_47", logic.CHECK, "E4", logic.DENIES).json()
        self.assertTrue(self.element(reply, "E1")["suspendue"])
        self.assertEqual(len(reply["historique"]), 3)
        self.assertEqual(reply["historique"][-1]["commentaire"], "vu")
        line = [c for c in self.web.get("/api/etat").json()["cas"] if c["numero"] == "cas_47"][0]
        self.assertTrue(line["suspendue"])

    def test_false_alert_locks(self):
        self.decide("cas_47", logic.CHECK, "E4", logic.CONFIRMS)
        self.decide("cas_47", logic.CONCLUSION, "", logic.FALSE_ALERT)
        self.assertIn("fausse alerte", self.element(self.case("cas_47"), "E1")["verrou"])
        self.assertEqual(self.decide("cas_47", logic.ACTION, "E1", logic.APPROVED).status_code, 403)

    # ---------- Deux onglets ----------
    def test_stale_page_is_refused(self):
        """Une décision prise sur un état périmé est refusée, et rien n'est écrit."""
        self.assertEqual(self.decide("cas_47", logic.CHECK, "E4", logic.CONFIRMS, version=0).status_code, 200)
        before = self.journal.read_bytes()
        reply = self.decide("cas_47", logic.CONCLUSION, "", "attaque", version=0)
        self.assertEqual(reply.status_code, 409)
        self.assertIn("autre onglet", reply.json()["message"])
        self.assertEqual(self.journal.read_bytes(), before)
        self.assertEqual(self.decide("cas_48", logic.CONCLUSION, "", "attaque", version=0).status_code, 200)   # un autre cas : permis

    def test_two_tabs_at_the_same_time(self):
        """Huit demandes en même temps avec le même état : une seule passe."""
        codes = []

        def send():
            codes.append(self.decide("cas_47", logic.CONCLUSION, "", "attaque", version=0).status_code)
        threads = [threading.Thread(target=send) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(codes.count(200), 1)
        self.assertEqual(codes.count(409), 7)

    # ---------- Futur ----------
    def test_future_never_sent(self):
        """À chaque pas du rejeu, aucun cas futur : ni dans l'état, ni ouvert, ni décidé, ni donné à l'assistant."""
        state = self.web.post("/api/rejeu", json={"action": "commencer"}).json()
        for n in range(1, 67):
            self.assertEqual(state["nb_arrives"], n)
            for number in re.findall(r"cas_(\d\d)", json.dumps(state)):
                self.assertLessEqual(int(number), n)
            self.assertEqual(state["filtres"][0]["nombre"], n)
            self.assertFalse(state["fini"])
            state = self.web.post("/api/rejeu", json={"action": "suivant"}).json()
        self.assertTrue(state["fini"])

        self.web.post("/api/rejeu", json={"action": "commencer"})
        future, unknown = self.web.get("/api/cas/cas_02"), self.web.get("/api/cas/cas_99")
        self.assertEqual((future.status_code, future.text), (unknown.status_code, unknown.text))   # la même réponse
        self.assertEqual(self.decide("cas_02", logic.CONCLUSION, "", "attaque", version=0).status_code, 404)
        self.assertEqual(self.web.post("/api/questions", json={"question": "?", "cas": "cas_02"}).status_code, 404)
        client = self.fake([("lire_cas", {"cas": "cas_47"})], answer("Je ne trouve pas.", kind="je_ne_sais_pas"))
        self.web.post("/api/questions", json={"question": "il y a quoi ensuite ?", "cas": "cas_01"})
        self.assertIn("pas encore arrivé", json.dumps(client.requests[-1], ensure_ascii=False))

    def test_answers_from_the_future_are_hidden(self):
        self.fake([("lire_cas", {"cas": "cas_47"})], answer("cas_47 a 851 flux.", [("cas_47", "nb_flux", "851")]))
        self.web.post("/api/questions", json={"question": "combien ?", "cas": "cas_47"})
        self.assertEqual(len(self.web.get("/api/questions").json()["echanges"]), 1)
        self.web.post("/api/rejeu", json={"action": "commencer"})
        self.assertEqual(self.web.get("/api/questions").json()["echanges"], [])

    # ---------- Ce qui ne doit jamais sortir ----------
    def test_nothing_secret_in_answers(self):
        """67 cas, avec et sans adresses : ni vraie étiquette, ni identifiant d'origine, ni chemin."""
        texts = [self.web.get("/api/etat").text, self.web.get("/").text]
        for incident in self.incidents:
            hidden = self.web.get("/api/cas/" + incident["numero"]).text
            self.assertIsNone(re.search(IP, hidden), incident["numero"])
            self.assertIsNone(re.search(r"machine_[A-Z]", hidden), incident["numero"])   # un seul nom par machine
            texts += [hidden, self.web.get("/api/cas/" + incident["numero"], params={"adresses": True}).text]
        for text in texts:
            for word in ["benign", "verite", "vérité", "vraie_etiquette", "incident_1", "incident_2", "/home/", "ANTHROPIC"]:
                self.assertNotIn(word, text)

    def test_addresses_on_demand(self):
        facts = assistant_tools.load_facts()["cas_47"]["adresses"]
        self.assertEqual(self.case("cas_47", adresses=True)["carte"]["source"], facts["machine_A"])
        self.assertRegex(self.case("cas_47")["carte"]["source"], r"^machine_\d+$")

    def test_map_uses_computed_facts(self):
        """Les nombres de la carte sont ceux de faits_assistant.json, et les machines non dessinées sont comptées."""
        for number, facts in assistant_tools.load_facts().items():
            drawn = self.case(number)["carte"]
            self.assertEqual(drawn["nb_flux"], facts["nb_flux"])
            self.assertLessEqual(len(drawn["cibles"]), 7)
            self.assertEqual(len(drawn["cibles"]) + drawn["non_dessinees"], facts["nb_machines_contactees"])

    def test_errors_say_nothing_technical(self):
        with patch.object(view, "case_view", side_effect=RuntimeError("secret /home/bedis")), patch("builtins.print"):
            reply = self.web.get("/api/cas/cas_47")
        self.assertEqual(reply.status_code, 500)
        self.assertNotIn("secret", reply.text)
        with patch.object(logic, "REPLAY_FILE", Path(self.folder.name) / "absent.json"):
            reply = self.web.get("/api/etat")
        self.assertEqual(reply.status_code, 503)
        self.assertNotIn(self.folder.name, reply.text)
        with patch.object(logic, "append_row", side_effect=OSError("/home/bedis")):
            reply = self.decide("cas_47", logic.CONCLUSION, "", "attaque")
        self.assertEqual(reply.status_code, 500)
        self.assertNotIn("/home", reply.text)

    # ---------- Autre site ----------
    def test_other_sites_are_refused(self):
        body = {"cas": "cas_47", "genre": "conclusion", "cle": "", "choix": "attaque", "commentaire": "", "version": 0}
        client = self.fake()
        for headers in [{"Origin": "http://evil.test"}, {"Origin": "null"}, {"Host": "evil.test"}, {"Host": "localhost:8501"},
                        {"Origin": "http://localhost:8501"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}]:
            for path, content in [("/api/decisions", body), ("/api/questions", {"question": "combien ?"}),
                                  ("/api/rejeu", {"action": "commencer"})]:
                self.assertEqual(self.web.post(path, json=content, headers=headers).status_code, 403, headers)
            self.assertEqual(self.web.get("/api/etat", headers=headers).status_code, 403, headers)
        no_origin = TestClient(server.app, base_url=SITE)
        self.assertEqual(no_origin.post("/api/decisions", json=body).status_code, 403)
        text = json.dumps(body)
        for kind in ["text/plain", "application/x-www-form-urlencoded"]:   # ce qu'un formulaire d'un autre site peut envoyer
            reply = self.web.post("/api/decisions", content=text, headers={"Content-Type": kind})
            self.assertEqual(reply.status_code, 415)
        self.assertFalse(self.journal.exists())
        self.assertEqual(client.requests, [])
        self.assertIsNone(server.session["arrives"])

    def test_invalid_requests(self):
        good = {"cas": "cas_47", "genre": "conclusion", "cle": "", "choix": "attaque", "commentaire": "", "version": 0}
        for change in [{"cas": "../../etc"}, {"genre": "autre"}, {"commentaire": "x" * 501}, {"version": "0"}, {"en_plus": 1}]:
            self.assertEqual(self.web.post("/api/decisions", json={**good, **change}).status_code, 422, change)
        self.assertEqual(self.web.post("/api/decisions", json={**good, "choix": "peut-être"}).status_code, 403)
        self.assertEqual(self.web.post("/api/questions", json={"question": "x" * 9000}).status_code, 413)
        self.assertEqual(self.web.post("/api/questions", json={"question": "   "}).status_code, 422)
        self.assertEqual(self.web.get("/docs").status_code, 404)
        self.assertEqual(self.web.get("/static/../server.py").status_code, 404)
        self.assertFalse(self.journal.exists())

    # ---------- Texte hostile ----------
    def test_strict_policy_and_no_html(self):
        """Aucun script en ligne ni ressource d'internet, et app.js n'écrit jamais de HTML."""
        policy = self.web.get("/").headers["content-security-policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("unsafe", policy)
        script = (STATIC / "app.js").read_text(encoding="utf-8")
        for word in ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "DOMParser"]:
            self.assertNotIn(word, script)
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<script(?![^>]*src=)|\son\w+=|style=", page))
        for name in ["index.html", "style.css", "app.js"]:
            text = (STATIC / name).read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
            self.assertNotIn("http", text.replace("https://", "http://"), name)
        self.assertTrue((STATIC / "commissioner-OFL.txt").exists())

    def test_hostile_comment_is_kept_as_text(self):
        """Un commentaire hostile revient tel quel, en JSON : c'est la page qui le montre avec textContent."""
        hostile = "<script>alert(1)</script>"
        reply = self.decide("cas_47", logic.CONCLUSION, "", "attaque", comment=hostile)
        self.assertEqual(reply.json()["historique"][0]["commentaire"], hostile)
        self.assertTrue(reply.headers["content-type"].startswith("application/json"))
        self.assertEqual(reply.headers["x-content-type-options"], "nosniff")

    # ---------- Assistant ----------
    def test_question_keeps_its_case(self):
        self.fake([("lire_cas", {"cas": "cas_47"})], answer("cas_47 a 9999 flux.", [("cas_47", "nb_flux", "9999")]))
        shown = self.web.post("/api/questions", json={"question": "combien ?", "cas": "cas_47"}).json()["echanges"][0]
        self.assertEqual(shown["cas"], "cas_47")
        self.assertEqual(len(shown["problemes"]), 2)   # l'avertissement du contrôle arrive jusqu'à la page
        self.assertEqual(shown["outils"], ["lire_cas (cas = cas_47)"])
        self.assertFalse(self.journal.exists())         # aucune décision écrite
        self.assertEqual(len(logic.questions_file().read_text(encoding="utf-8").splitlines()), 1)

    def test_no_double_question(self):
        """Pendant une question, une deuxième est refusée sans appel au LLM."""
        client = self.fake()
        with server.question_lock:
            self.assertEqual(self.web.post("/api/questions", json={"question": "encore ?"}).status_code, 409)
        self.assertEqual(client.requests, [])

    def test_assistant_failure(self):
        """Budget atteint ou clé absente : un message clair, et l'écran marche encore."""
        self.fake(llm.BudgetError("x"))
        shown = self.web.post("/api/questions", json={"question": "combien ?"}).json()["echanges"][0]
        self.assertIn("budget", shown["panne"])
        with patch.object(assistant, "check_key", side_effect=assistant.NoAnswer("La clé de l'API manque.")):
            shown = self.web.post("/api/questions", json={"question": "et là ?"}).json()["echanges"][1]
        self.assertIn("clé", shown["panne"])
        self.assertEqual(self.decide("cas_47", logic.CONCLUSION, "", "attaque").status_code, 200)

    def test_repeated_reminders_are_grouped(self):
        lines = view.group_reminders(["cas_01 : incertain.", "cas_02 : incertain.", "Mémoire."])
        self.assertEqual(lines, ["cas_01, cas_02 : incertain.", "Mémoire."])

    # ---------- Affichage ----------
    def test_same_filters_as_streamlit(self):
        """Chaque filtre commun donne les mêmes cas que logic.matches_filter."""
        self.decide("cas_47", logic.CONCLUSION, "", "attaque")
        rows, _ = logic.read_journal()
        state = self.web.get("/api/etat").json()
        for name in logic.FILTERS:
            expected = [i["numero"] for i in logic.sort_by_priority(self.incidents)
                        if logic.matches_filter(i, logic.compute_state(i, rows), name)]
            self.assertEqual([c["numero"] for c in state["cas"] if name in c["filtres"]], expected)

    def test_french_numbers(self):
        for text, expected in [("7458.0 octets", "7458 octets"), ("seuil 0.182.", "seuil 0,182."), ("T1499.002", "T1499.002"),
                               ("192.168.10.50", "192.168.10.50")]:
            self.assertEqual(view.french_numbers(text), expected)

    def test_demo_journal_and_damaged_lines(self):
        state = self.web.get("/api/etat").json()
        self.assertEqual(state["journal_de_demo"], self.journal.name)
        self.journal.write_text("pas du JSON\n", encoding="utf-8")
        self.assertEqual(self.web.get("/api/etat").json()["lignes_abimees"], 1)
        with patch.object(logic, "JOURNAL_FILE", logic.REAL_JOURNAL_FILE):
            self.assertEqual(self.web.get("/api/etat").json()["journal_de_demo"], "")

    # ---------- Démarrage ----------
    def test_starts_without_llm_and_streamlit_unchanged(self):
        """Le serveur démarre sans charger le client du LLM. L'écran Streamlit ne dépend pas de FastAPI."""
        code = "import sys; sys.path.insert(0, 'src'); from isocrates.web import server; assert 'anthropic' not in sys.modules"
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr[-500:])
        for path in (ROOT / "src" / "isocrates" / "app").glob("*.py"):
            self.assertNotIn("isocrates.web", path.read_text(encoding="utf-8"), path.name)
        self.assertIn('host="127.0.0.1"', (ROOT / "src" / "isocrates" / "web" / "server.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
