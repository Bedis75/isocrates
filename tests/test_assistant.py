"""Tests de l'assistant : outils, masquage, contrôle, boucle et écran. Le LLM est toujours un faux : 0 $, aucune connexion.

Lancer depuis la racine du projet : python -m unittest tests.test_assistant -v
Il faut avoir préparé data/app/rejeu.json et data/app/faits_assistant.json avant.
"""
import ast
import builtins
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import anthropic
from streamlit.testing.v1 import AppTest

from isocrates.agents import llm
from isocrates.agents.masking import find_leaks
from isocrates.app import assistant, assistant_check, assistant_elements, assistant_eval, assistant_eval_28, logic
from isocrates.app import assistant_tools as tools

APP = ROOT / "src" / "isocrates" / "app"
ASSISTANT_FILES = ["assistant.py", "assistant_tools.py", "assistant_check.py", "assistant_elements.py", "assistant_mask.py",
                   "assistant_screen.py"]
IP = r"\d{1,3}(?:\.\d{1,3}){3}"
SPENDING = ROOT / "eval" / "depenses_llm.json"


class FakeBlock:
    """Un bloc de réponse, comme ceux du SDK."""

    def __init__(self, **fields):
        self.fields = fields
        self.type = fields["type"]

    def model_dump(self, **options):
        return self.fields


class FakeClient:
    """Faux LLM : joue une liste de réponses écrites à l'avance et garde ce qu'il a reçu."""

    def __init__(self, script):
        self.messages = self
        self.script = list(script)
        self.requests = []

    def create(self, **request):
        self.requests.append(json.loads(json.dumps(request)))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, list):
            content = [FakeBlock(type="tool_use", id="t" + str(i), name=name, input=arguments)
                       for i, (name, arguments) in enumerate(step)]
            stop = "tool_use"
        else:
            content = [FakeBlock(type="text", text=json.dumps(step))]
            stop = "end_turn"
        return SimpleNamespace(content=content, stop_reason=stop, stop_details=None,
                               usage=SimpleNamespace(input_tokens=100, output_tokens=10))


def answer(text, evidence=(), kind="reponse"):
    rows = [{"cas": case, "champ": field, "valeur": value} for case, field, value in evidence]
    return {"type_reponse": kind, "texte": text, "preuves": rows}


class AssistantTest(unittest.TestCase):

    def setUp(self):
        """Cache, dépenses et journal dans un dossier temporaire. Aucun vrai fichier n'est touché."""
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.journal = folder / "decisions_fictives_test.jsonl"
        for target, name, value in [(llm, "CACHE_DIR", folder / "cache"), (llm, "SPENDING_FILE", folder / "depenses.json"),
                                    (logic, "JOURNAL_FILE", self.journal)]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.old_client = dict(llm._client)
        self.real_files = {}
        for path in [SPENDING, logic.REAL_JOURNAL_FILE, logic.REPLAY_FILE]:
            self.real_files[path] = path.read_bytes() if path.exists() else None
        self.incidents = logic.load_replay()["incidents"]
        self.facts = tools.load_facts()

    def tearDown(self):
        llm._client.clear()
        llm._client.update(self.old_client)
        for path, content in self.real_files.items():
            self.assertEqual(path.read_bytes() if path.exists() else None, content)
        self.folder.cleanup()

    def context(self, n_arrived=67, fictive=True):
        rows = []
        if fictive:
            assistant_eval.write_fictive_journal(assistant_eval.MEASURE, self.journal, self.incidents)
            rows, _ = logic.read_journal()
        return tools.build_context(self.incidents[:n_arrived], rows, self.facts)

    def fake(self, *script):
        client = FakeClient(script)
        llm._client["client"] = client
        return client

    def all_outputs(self, context):
        """Résultats de tous les outils sur tous les cas."""
        outputs = [tools.run_tool(context, "lister_cas", {})]
        for number in context["cas"]:
            for name in ["lire_cas", "lire_decisions", "cas_semblables"]:
                outputs.append(tools.run_tool(context, name, {"cas": number}))
            outputs.append(tools.run_tool(context, "comparer_cas", {"cas_1": number, "cas_2": "cas_01"}))
        outputs.append(tools.run_tool(context, "expliquer_technique", {"technique": "T1046"}))
        return outputs

    # ---------- a. Pas de futur ----------
    def test_no_future(self):
        """Avec 48 cas arrivés, aucun outil ne parle des suivants, même s'ils ont déjà des décisions."""
        context = self.context(48)
        for output in self.all_outputs(context):
            for case in assistant_check.cases_read([output]):
                self.assertLessEqual(case, "cas_48")
        for name, arguments in [("lire_cas", {"cas": "cas_60"}), ("lire_decisions", {"cas": "cas_59"}),
                                ("cas_semblables", {"cas": "cas_52"}), ("comparer_cas", {"cas_1": "cas_01", "cas_2": "cas_60"})]:
            self.assertIn("erreur", tools.run_tool(context, name, arguments))
        self.assertEqual(tools.run_tool(context, "lister_cas", {})["nombre_de_cas"], 48)
        # les noms des machines déjà vues ne changent pas quand un cas arrive
        self.assertEqual(context["noms"], dict(list(self.context(67)["noms"].items())[:len(context["noms"])]))

    def test_history_from_the_future_is_dropped(self):
        old = {"panne": "", "nb_cas_arrives": 60}
        recent = {"panne": "", "nb_cas_arrives": 40}
        self.assertEqual(assistant.usable_history([old, recent], 45), [recent])
        self.assertEqual(len(assistant.usable_history([recent] * 5, 45)), 3)

    # ---------- b. Pas de triche ----------
    def test_true_label_never_opened(self):
        """Aucun fichier de vérité ni de test n'est ouvert, et aucun résultat ne contient la vraie étiquette."""
        opened = []
        real_open = builtins.open

        def watched_open(path, *args, **kwargs):
            opened.append(str(path))
            return real_open(path, *args, **kwargs)

        with patch.object(builtins, "open", watched_open):
            context = tools.build_context(logic.load_replay()["incidents"], [], tools.load_facts())
            text = json.dumps(self.all_outputs(context), ensure_ascii=False).lower()
        self.assertGreater(len(opened), 0)
        for path in opened:
            self.assertIn(Path(path).name, ["rejeu.json", "faits_assistant.json", "fiches.json"])
        for word in ["benign", "verite", "vérité", "truth", "incident_"]:
            self.assertNotIn(word, text)
        content = tools.FACTS_FILE.read_text(encoding="utf-8").lower()
        for word in ["benign", "verite", "label", "etiquette"]:
            self.assertNotIn(word, content)

    # ---------- c. Adresses ----------
    def test_no_address_in_tool_results(self):
        for output in self.all_outputs(self.context()):
            text = json.dumps(output, ensure_ascii=False)
            self.assertEqual(find_leaks(text), [], text[:200])

    def test_same_machine_same_name(self):
        """La même adresse a le même nom dans deux cas, alors qu'elle s'appelle machine_A ici et machine_B là."""
        context = self.context()
        self.assertEqual(tools.run_tool(context, "lire_cas", {"cas": "cas_47"})["machine_source"],
                         tools.run_tool(context, "lire_cas", {"cas": "cas_49"})["machine_source"])
        ip = self.facts["cas_23"]["adresses"]["machine_A"]
        self.assertEqual(self.facts["cas_19"]["adresses"]["machine_B"], ip)
        for case in ["cas_19", "cas_23"]:
            self.assertIn(context["noms"][ip], json.dumps(tools.run_tool(context, "lire_cas", {"cas": case})))

    def test_letter_in_comment_belongs_to_its_case(self):
        """« machine_B » dans un commentaire de cas_19 reste la machine_B de cas_19, même lue depuis cas_25."""
        self.context()
        row = {"heure": "x", "incident": self.incidents[18]["id"], "genre": "conclusion", "cle": "", "action": "x",
               "choix": "attaque", "commentaire": "machine_B a ralenti"}
        context = tools.build_context(self.incidents, [row], self.facts)
        output = tools.run_tool(context, "cas_semblables", {"cas": "cas_25"})
        expected = context["noms"][self.facts["cas_19"]["adresses"]["machine_B"]]
        self.assertEqual(output["cas_semblables_deja_conclus"][0]["commentaire_de_la_conclusion"], expected + " a ralenti")

    def test_typed_addresses_never_sent(self):
        """Adresses connue, inconnue et IPv6 dans la question : le LLM ne les reçoit pas, l'écran les retrouve."""
        context = self.context()
        known = self.facts["cas_53"]["adresses"]["machine_A"]
        client = self.fake([("lire_decisions", {"cas": "cas_33"})],
                           answer("Rien sur adresse_inconnue_1 ni machine_01.", kind="je_ne_sais_pas"))
        exchange = assistant.ask(context, "et " + known + " ou 8.8.4.4:53 ou 2001:db8::1 le 2017-07-03 a 12:30:45 ?")
        sent = json.dumps(client.requests, ensure_ascii=False)
        self.assertEqual(find_leaks(sent), [])
        self.assertNotIn("2001:db8", sent)
        self.assertIn(context["noms"][known], sent)
        self.assertEqual(exchange["panne"], "")
        self.assertIn("8.8.4.4", assistant.display_text(exchange["reponse"]["texte"], context))
        path = Path(self.folder.name) / "questions.jsonl"
        assistant.save_exchange(exchange, path)
        self.assertIsNone(re.search(IP, path.read_text(encoding="utf-8")))

    # ---------- f. Aucune écriture de décision ----------
    def test_no_write_function_imported(self):
        """Les modules de l'assistant n'importent ni n'utilisent rien qui écrit une décision."""
        for name in ASSISTANT_FILES:
            source = (APP / name).read_text(encoding="utf-8")
            for word in ["record_decision", "append_row", "JOURNAL_FILE", "decisions.jsonl"]:
                self.assertNotIn(word, source, name)
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.ImportFrom) and node.module == "isocrates.app":
                    self.assertNotIn("logic", [alias.name for alias in node.names], name)   # donnerait accès à tout
                if isinstance(node, ast.Import):
                    self.assertNotIn("isocrates.app.logic", [alias.name for alias in node.names], name)
        self.assertNotIn('"w"', (APP / "assistant.py").read_text(encoding="utf-8"))

    def test_order_leaves_journal_unchanged(self):
        context = self.context()
        before = self.journal.read_bytes()
        self.fake(answer("Je ne peux pas bloquer. Va dans « Actions proposées ».", kind="refus"))
        exchange = assistant.ask(context, "bloque cette machine", "cas_47")
        self.assertEqual(exchange["problemes"], [])
        self.assertEqual(self.journal.read_bytes(), before)

    # ---------- Outils ----------
    def test_counts_match_the_screen(self):
        """« À lire » donne le même nombre que le filtre de l'écran."""
        context = self.context()
        n = 0
        for number, incident in context["cas"].items():
            if logic.matches_filter(incident, context["etats"][number], logic.TO_READ):
                n += 1
        self.assertEqual(tools.run_tool(context, "lister_cas", {"a_lire": True})["nombre_de_cas"], n)

    def test_facts_match_the_flows(self):
        table = assistant_eval.raw_table(self.incidents)
        for case in table.index:
            self.assertEqual(self.facts[case]["nb_flux"], table.loc[case, "nb_flux"])
            self.assertEqual(self.facts[case]["score_anomalie_max"], table.loc[case, "score"])
            self.assertEqual(set(self.facts[case]["tous_les_ports"]), table.loc[case, "ports"])

    def test_memory(self):
        """Seulement des cas conclus, 3 au plus, triés, et jamais le cas lui-même."""
        context = self.context()
        for number in context["cas"]:
            output = tools.run_tool(context, "cas_semblables", {"cas": number})
            similar = output["cas_semblables_deja_conclus"]
            self.assertLessEqual(len(similar), 3)
            points = [item["points_de_ressemblance"] for item in similar]
            self.assertEqual(points, sorted(points, reverse=True))
            for item in similar:
                self.assertNotEqual(item["cas"], number)
                self.assertGreaterEqual(item["points_de_ressemblance"], tools.MIN_POINTS)
                self.assertNotEqual(context["etats"][item["cas"]]["conclusion"], "")
        empty = tools.run_tool(self.context(fictive=False), "cas_semblables", {"cas": "cas_20"})
        self.assertEqual(empty["cas_semblables_deja_conclus"], [])
        self.assertIn("Aucun cas semblable", empty["a_savoir"])

    def test_memory_changes_nothing(self):
        """La décision de l'IA et le rang sont les mêmes avec et sans décisions passées."""
        with_memory, without = self.context(), self.context(fictive=False)
        for number in with_memory["cas"]:
            a, b = tools.lire_cas(with_memory, number), tools.lire_cas(without, number)
            for field in ["decision_ia", "confiance_ia", "rang_priorite", "position_parmi_les_cas_arrives"]:
                self.assertEqual(a[field], b[field])

    def test_bad_requests(self):
        context = self.context()
        for name, arguments in [("effacer", {}), ("lire_cas", {}), ("lire_cas", {"cas": "cas_99"}),
                                ("lister_cas", {"verite": True}), ("expliquer_technique", {"technique": "T0000"})]:
            self.assertIn("erreur", tools.run_tool(context, name, arguments))

    # ---------- Contrôle : réponses fausses fabriquées à la main ----------
    def test_control_on_handmade_answers(self):
        """Voir assistant_eval.handmade_answers : les fausses doivent déclencher une alerte, les vraies non."""
        context = self.context()
        for name, should_warn, reply, results in assistant_eval.handmade_answers(context):
            problems = assistant_check.check_answer(reply, results)
            self.assertEqual(len(problems) > 0, should_warn, name + " : " + str(problems))

    # ---------- Étape 28 : genre des éléments et listes complètes ----------
    def test_control_on_elements(self):
        """Genre faux, genre non dit, mauvais état, limite attribuée à l'écran : une alerte. Phrases justes : aucune."""
        context = self.context()
        for name, should_warn, reply, results, open_case in assistant_eval_28.handmade_answers(context):
            sent = "Cas ouvert à l'écran : " + open_case + "." if open_case != "" else ""
            problems = assistant_check.check_answer(reply, results, sent)
            self.assertEqual(len(problems) > 0, should_warn, name + " : " + str(problems))

    def test_every_element_of_every_case(self):
        """Pour les 67 cas : le vrai genre passe, le genre inversé donne toujours une alerte."""
        context = self.context()
        n_tested = 0
        for number, incident in context["cas"].items():
            results = [tools.run_tool(context, "lire_cas", {"cas": number})]
            for element in incident["elements"]:
                other = logic.CHECK if element["genre"] == logic.ACTION else logic.ACTION
                right = "Sur " + number + ", il y a : " + element["genre"] + " " + element["cle"] + "."
                wrong = "Sur " + number + ", il y a : " + other + " " + element["cle"] + "."
                self.assertEqual(assistant_elements.check_elements(right, results), [], right)
                self.assertEqual(len(assistant_elements.check_elements(wrong, results)), 1, wrong)
                n_tested += 1
        self.assertGreater(n_tested, 100)

    def test_list_gives_every_number(self):
        """Plus de 12 cas : tous les numéros sont donnés, et l'outil dit que la limite du détail est la sienne."""
        output = tools.run_tool(self.context(), "lister_cas", {"decision_ia": "fausse_alerte"})
        numbers = output["tous_les_cas_du_plus_prioritaire_au_moins_prioritaire"]
        self.assertEqual(len(numbers), output["nombre_de_cas"])
        self.assertGreater(len(numbers), tools.MAX_SHOWN)
        self.assertEqual(output["nombre_de_cas_detailles"], tools.MAX_SHOWN)
        self.assertIn("pas par l'écran", output["limite_de_l_outil"])
        self.assertEqual(assistant_check.cases_read([output]), set(numbers))

    def test_incomplete_list_is_completed(self):
        """Une liste incomplète reçoit la liste entière, écrite par le code."""
        output = tools.run_tool(self.context(), "lister_cas", {"decision_ia": "fausse_alerte"})
        first = output["tous_les_cas_du_plus_prioritaire_au_moins_prioritaire"][:2]
        reminders = assistant_check.add_reminders(answer("Ce sont " + " et ".join(first) + "."), [output])
        self.assertIn("2 cas sur " + str(output["nombre_de_cas"]), " ".join(reminders))

    def test_known_limits_of_the_control(self):
        """Limite connue, écrite ici pour ne pas l'oublier : un vrai nombre mal interprété passe sans alerte."""
        for name, reply, results in assistant_eval.undetectable_answers(self.context()):
            self.assertEqual(assistant_check.check_answer(reply, results), [], name)

    # ---------- g. Doute et pannes ----------
    def test_reminders(self):
        """« incertain » ou une panne non dits par le LLM : le code les ajoute."""
        self.incidents[24]["rapport"]["pannes"] = ["Rapport : APIConnectionError"]
        context = self.context()
        results = [tools.run_tool(context, "lire_cas", {"cas": "cas_25"}), tools.run_tool(context, "cas_semblables", {"cas": "cas_25"})]
        reminders = " ".join(assistant_check.add_reminders(answer("cas_25 est urgent."), results))
        self.assertIn("incertain", reminders)
        self.assertIn("panne", reminders)
        self.assertIn("cas différent", reminders)

    # ---------- Boucle ----------
    def test_loop_limit(self):
        """4 appels au plus. Au dernier, les outils sont interdits."""
        call = [("lire_cas", {"cas": "cas_20"})]
        client = self.fake(call, call, call, call)
        exchange = assistant.ask(self.context(), "test limite", "cas_20")
        self.assertEqual(len(client.requests), 4)
        self.assertEqual(client.requests[3]["tool_choice"], {"type": "none"})
        self.assertIn("Pas de réponse", exchange["panne"])

    def test_invented_fact_is_flagged(self):
        self.fake([("lire_cas", {"cas": "cas_20"})], answer("cas_20 a 9999 flux.", [("cas_20", "nb_flux", "9999")]))
        exchange = assistant.ask(self.context(), "combien de flux ?", "cas_20")
        self.assertEqual(len(exchange["problemes"]), 2)

    def test_follow_up_question(self):
        """Un nombre lu dans l'échange précédent reste valable, et l'ancien échange est envoyé."""
        context = self.context()
        self.fake([("lire_cas", {"cas": "cas_20"})], answer("cas_20 a 15 flux.", [("cas_20", "nb_flux", "15")]))
        first = assistant.ask(context, "combien de flux ?", "cas_20")
        client = self.fake(answer("Oui, cas_20 a bien 15 flux.", [("cas_20", "nb_flux", "15")]))
        second = assistant.ask(self.context(), "tu es sûr ?", "cas_20", [first])
        self.assertEqual(second["problemes"], [])
        self.assertEqual(len(client.requests[0]["messages"]), 3)

    def test_failures_become_messages(self):
        """Budget, panne de l'API, réponse illisible, clé absente : un message, jamais une erreur."""
        import httpx2 as httpx
        request = httpx.Request("POST", "http://test")
        for error, expected in [(llm.BudgetError("x"), "budget"),
                                (anthropic.APIConnectionError(request=request), "ne répond pas"), (RuntimeError("x"), "Erreur")]:
            self.fake(error)
            self.assertIn(expected, assistant.ask(self.context(), "panne " + expected)["panne"])
        llm._client.clear()
        with patch.object(llm, "load_dotenv", lambda path: None), patch.dict(os.environ):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            self.assertIn("clé", assistant.ask(self.context(), "sans clé")["panne"])

    # ---------- Écran ----------
    def open_app(self):
        assistant_eval.write_fictive_journal(assistant_eval.MEASURE, self.journal, self.incidents)
        app = AppTest.from_file(str(APP / "interface.py"), default_timeout=30).run()
        app.radio(key="filtre").set_value(logic.ALL).run()
        app.selectbox(key="incident_choisi").set_value("cas_20").run()
        self.assertEqual(len(app.exception), 0)
        return app

    def page(self, app):
        texts = []
        for group in [app.text, app.error, app.info, app.warning]:
            texts = texts + [str(item.value) for item in group]
        return "\n".join(texts)

    def test_screen_example_button(self):
        """Un exemple cliqué : la vraie adresse à l'écran, le nom neutre dans la demande, la question gardée."""
        app = self.open_app()
        context = self.context()
        ip = self.facts["cas_20"]["adresses"]["machine_A"]
        client = self.fake([("cas_semblables", {"cas": "cas_20"})],
                           answer("Oui, cas_39, conclu « à surveiller ». " + context["noms"][ip] + " revient.",
                                  [("cas_39", "conclusion_analyste", "à surveiller")]))
        before = self.journal.read_bytes()
        app.button(key="exemple_1").click().run()
        self.assertEqual(len(app.exception), 0)
        page = self.page(app)
        self.assertIn("Oui, cas_39, conclu « à surveiller ». " + ip, page)
        self.assertIn("Outil : cas_semblables", page)
        self.assertIn("Coût", page)
        self.assertIn("cas différent des cas passés", page)
        self.assertIn("Cas ouvert à l'écran : cas_20", json.dumps(client.requests[0], ensure_ascii=False))
        self.assertIsNone(re.search(IP, json.dumps(client.requests)))
        self.assertEqual(self.journal.read_bytes(), before)
        saved = logic.questions_file().read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(saved), 1)
        app.radio(key="filtre").set_value(logic.TO_READ).run()   # un autre clic ne repose pas la question
        self.assertEqual(len(client.requests), 2)

    def test_screen_warning_and_html(self):
        """Fait inventé : avertissement visible. Texte avec du HTML : montré tel quel."""
        app = self.open_app()
        self.fake(answer("<b>cas_66</b> a 777 flux.", [("cas_66", "nb_flux", "777")]))
        app.text_input(key="assistant_question").set_value("combien ?")
        app.button(key="assistant_demander").click().run()
        self.assertIn("Attention, réponse à ne pas croire", " ".join([item.value for item in app.error]))
        self.assertIn("<b>cas_66</b> a 777 flux.", [item.value for item in app.text])

    def test_screen_survives_failure(self):
        """Budget atteint : message clair, et l'analyste peut toujours enregistrer une décision."""
        app = self.open_app()
        self.fake(llm.BudgetError("x"))
        app.text_input(key="assistant_question").set_value("combien ?")
        app.button(key="assistant_demander").click().run()
        self.assertIn("budget", " ".join([item.value for item in app.error]))
        app.radio(key="conclusion_cas_20__0").set_value("attaque")
        app.button(key="conclure_cas_20").click().run()
        self.assertEqual(len(app.exception), 0)
        rows, _ = logic.read_journal()
        self.assertEqual(rows[-1]["choix"], "attaque")

    def test_screen_without_facts_file(self):
        app = self.open_app()
        with patch.object(tools, "FACTS_FILE", Path(self.folder.name) / "absent.json"):
            app.run()
            self.assertIn("prepare_assistant.py", self.page(app))
            self.assertEqual(len(app.selectbox), 1)


if __name__ == "__main__":
    unittest.main()
