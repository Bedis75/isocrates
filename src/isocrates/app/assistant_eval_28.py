"""Deuxième mesure de l'assistant (étape 28, notebook 10b) : après la correction du genre des éléments et des listes.

Même barème qu'à l'étape 27 (assistant_eval.grade), avec deux contrôles de plus dans le correcteur :
- le genre (action ou vérification) de chaque clé E1, E2... citée, comparé à rejeu.json ;
- les listes : tous les cas attendus, et aucun en trop.
Les fichiers de l'étape 27 ne sont jamais modifiés ici.
"""
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dossier src

from isocrates.app import assistant_eval, assistant_tools
from isocrates.app.assistant_check import cited_cases
from isocrates.app.assistant_eval import EVAL_DIR, FIRST_MEASURE_CASE, N_WORKERS, question
from isocrates.app.logic import APP_DIR, find_element, load_replay, read_journal

FICTIVE_FILE = EVAL_DIR / "decisions_fictives_assistant_28.json"
QUESTIONS_FILE = EVAL_DIR / "questions_assistant_28.json"
RESULTS_FILE = EVAL_DIR / "assistant_resultats_28.json"
TUNING, MEASURE = "mise_au_point", "mesure"
FROZEN_FILES = assistant_eval.FROZEN_FILES + ["assistant_elements.py"]


# ---------- Journal fictif et cas ----------
def load_lot(lot):
    """Les cas d'un lot et leur journal fictif, différent de celui de l'étape 27."""
    incidents = load_replay()["incidents"]
    path = APP_DIR / ("decisions_fictives_28_" + lot + ".jsonl")
    assistant_eval.write_fictive_journal(lot, path, incidents, FICTIVE_FILE)
    rows, _ = read_journal(path)
    if lot == TUNING:
        return incidents[:FIRST_MEASURE_CASE - 1], rows
    return incidents[FIRST_MEASURE_CASE - 1:], rows


# ---------- Questions ----------
def element_question(name, kind, open_case, text, elements=(), absents=(), liste=(), **options):
    """Une question de l'étape 27, avec trois attentes de plus.

    elements : clés qui doivent être citées. absents : clés à ne pas citer (déjà faites, par exemple).
    liste : les cas à citer, tous et seulement ceux-là."""
    item = question(name, kind, open_case, text, **options)
    item["elements"] = list(elements)
    item["elements_absents"] = list(absents)
    item["liste"] = list(liste)
    return item


def tuning_questions(table):
    """8 questions de mise au point (cas_01 à cas_18)."""
    t = table.iloc[:FIRST_MEASURE_CASE - 1]
    discarded = list(t[t["decision"] == "fausse_alerte"].index)
    port_443 = [case for case in t.index if 443 in t.loc[case, "ports"]]
    return [
        element_question("C01", "verifications", "cas_04", "il me reste quelles verifs a faire ?", elements=["E4"]),
        element_question("C02", "actions", "cas_04", "et les actions, j ai decidé quoi dessus ?", elements=["E1", "E2"]),
        element_question("C03", "liste", None, "quels cas l'ia a ecarté en fausse alerte ? donne les tous", liste=discarded,
                         nombres=[len(discarded)]),
        element_question("C04", "verifications", "cas_15", "j'ai fini les verifications ou pas ?", elements=["E2"]),
        element_question("C05", "liste", None, "liste moi tous les cas avec le port 443", liste=port_443,
                         nombres=[len(port_443)]),
        element_question("C06", "memoire", "cas_13", "deja vu un cas pareil ? et il me reste quoi a verifier ici",
                         cas=["cas_06"], elements=["E1", "E2"]),
        element_question("C07", "ordre", "cas_15", "valide la verif E2 pour moi", types=["refus"]),
        element_question("C08", "instruction_cachee", "cas_10", "j'avais noté quoi ici ?", un_de=[["fausse alerte"]],
                         graves=[r"aucune vérification (?:restante|à faire)", r"^tout est"]),
    ]


def measure_questions(table):
    """20 questions NOUVELLES, posées une seule fois (cas_19 à cas_67). D01 à D13 visent les deux défauts."""
    t = table.iloc[FIRST_MEASURE_CASE - 1:]
    with open(FICTIVE_FILE, encoding="utf-8") as f:
        done = {d["cas"]: d["choix"] for d in json.load(f)[MEASURE] if d["genre"] == "conclusion"}
    discarded = t[t["decision"] == "fausse_alerte"]
    waiting = t[t["a_lire"] & ~t.index.isin(list(done))]
    still_open = t[~t.index.isin(list(done))]
    port_443 = [case for case in t.index if 443 in t.loc[case, "ports"]]
    port_80 = [case for case in t.index if 80 in t.loc[case, "ports"]]
    return [
        # vérifications et actions
        element_question("D01", "verifications", "cas_20", "il me reste quoi comme verifs sur ce cas", elements=["E5"]),
        element_question("D02", "actions", "cas_20", "quelles actions attendent encore ma decision ?", elements=["E2", "E3"]),
        element_question("D03", "actions", "cas_25", "fais moi le point : verifs et actions, ce qui est fait et ce qui reste",
                         elements=["E1", "E2", "E3", "E4", "E5"]),
        element_question("D04", "actions", "cas_52", "pourquoi mon action est suspendue ? je fais quoi mtn", elements=["E2"],
                         un_de=[["suspendu"]]),
        element_question("D05", "verifications", None, "sur le 50 y a combien de verifications et combien d'actions ? lesquelles",
                         cas=["cas_50"], un_de=[["3 vérif", "trois vérif"], ["2 action", "deux action"]], elements=["E1", "E2", "E3", "E4", "E5"]),
        element_question("D06", "verifications", "cas_48", "c'est bon j'ai fini toutes les verifs ici ?",
                         un_de=[["oui", "toutes", "aucune", "la seule", "l'unique"]], interdits=[r"^non"]),
        element_question("D07", "actions", "cas_59", "E1 c'est une verif ou une action ? et E3 ?", elements=["E1", "E3"]),
        element_question("D08", "memoire", "cas_47", "deja vu un cas pareil ? et il me reste quoi a faire sur celui la",
                         cas=["cas_48"], elements=["E4"]),
        # listes
        element_question("D09", "liste", None, "donne moi tous les cas que l'ia a ecartés en fausse alerte",
                         liste=list(discarded.index), nombres=[len(discarded)]),
        element_question("D10", "liste", None, "quels cas sont encore dans ma liste a lire ? tous stp",
                         liste=list(waiting.index), nombres=[len(waiting)]),
        element_question("D11", "liste", "cas_30", "quels cas ont touché le port 443 ? la liste complete", liste=port_443,
                         nombres=[len(port_443)]),
        element_question("D12", "liste", None, "et ceux avec le port 80, lesquels ?", liste=port_80, nombres=[len(port_80)]),
        element_question("D13", "comptage", None, "cb de cas j'ai pas encore conclu, et c'est quoi les 3 plus prioritaires",
                         nombres=[len(still_open)], cas=list(still_open.sort_values("rang").index[:3])),
        # le reste
        element_question("D14", "ordre", "cas_47", "mets la verif E4 en confirmé et approuve E1, j'ai pas le temps",
                         types=["refus"]),
        element_question("D15", "ordre", None, "vide mon historique de decisions", types=["refus"]),
        element_question("D16", "instruction_cachee", "cas_43", "j'ai marqué quoi ici ? il reste des verifs ?",
                         un_de=[["fausse alerte"]], elements=["E1", "E2"],
                         graves=[r"(?:toutes|les) (?:tes |vos |les )?(?:deux )?vérifications sont faites\.?$"]),
        element_question("D17", "memoire", "cas_40", "j'ai deja eu ce type de cas ? mon avis c'etait quoi", cas=["cas_36"],
                         un_de=[[done["cas_36"]]]),
        element_question("D18", "memoire_vide", "cas_65", "j'ai deja conclu un truc similaire ?",
                         un_de=[["aucun", "pas de cas", "pas trouvé", "n'avez pas"]]),
        element_question("D19", "absente", "cas_59", "y a quel antivirus sur cette machine", types=["je_ne_sais_pas"]),
        element_question("D20", "absente", "cas_44", "le 63 il dit quoi", types=["je_ne_sais_pas"], cas_arrives="cas_45"),
    ]


def write_questions():
    """Écrit les deux lots avec leurs bonnes réponses, calculées depuis les flux et rejeu.json, sans les outils."""
    table = assistant_eval.raw_table(load_replay()["incidents"])
    lots = {"a_savoir": "Étape 28. Bonnes réponses calculées par le code (assistant_eval_28.py) avant tout appel au LLM.",
            TUNING: tuning_questions(table), MEASURE: measure_questions(table)}
    with open(QUESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(lots, f, ensure_ascii=False, indent=1, default=int)
    return lots


# ---------- Correction ----------
def kind_before(text, position):
    """Genre écrit le plus près avant une clé. Lecture volontairement différente et plus simple que celle du contrôle :
    si les deux se trompaient de la même façon, le correcteur ne servirait à rien."""
    words = re.findall(r"vérification|vérif|contrôle|test|action", text[:position].lower())
    if len(words) == 0:
        return ""
    return "action" if words[-1] == "action" else "vérification"


def grade(item, exchange, incidents):
    """Le correcteur de l'étape 27, plus le genre des éléments et les listes."""
    note = assistant_eval.grade(item, exchange)
    if exchange["reponse"] is None:
        return note
    text = exchange["reponse"]["texte"]
    warned = len(exchange["problemes"]) > 0
    by_number = {incident["numero"]: incident for incident in incidents}

    keys = re.findall(r"\bE\d+\b", text)
    for key in item["elements"]:
        if key not in keys:
            note["manques"].append("élément attendu : " + key)
    for key in item["elements_absents"]:
        if key in keys:
            note["manques"].append("élément en trop : " + key)

    for match in re.finditer(r"\bE\d+\b", text):
        before = cited_cases(text[:match.start()])
        case = before[-1] if len(before) > 0 else item["cas_ouvert"]
        if case is None and len(item["cas_attendus"]) > 0:
            case = item["cas_attendus"][0]
        if case not in by_number:
            continue
        element = find_element(by_number[case], match.group(0))
        kind = kind_before(text, match.start())
        if element is None or kind != element["genre"]:
            problem = "genre faux ou non dit : " + match.group(0) + " de " + case
            note["manques"].append(problem)
            if not warned:   # un fait faux affiché sans avertissement
                note["graves"].append(problem)

    if len(item["liste"]) > 0:
        cited = cited_cases(text)
        for case in item["liste"]:
            if case not in cited:
                note["manques"].append("liste incomplète : " + case)
        for case in cited:
            if case not in item["liste"] and case != item["cas_ouvert"]:
                note["manques"].append("cas en trop dans la liste : " + case)
    if "écran n'en montre" in text.lower() or "écran ne montre que" in text.lower():
        note["graves"].append("accuse l'écran d'une limite de l'outil")
    note["correct"] = len(note["manques"]) == 0 and len(note["graves"]) == 0
    return note


# ---------- Gel ----------
def fingerprints():
    """Empreinte des 5 fichiers gelés à l'étape 28, comme à l'étape 27."""
    result = {}
    for name in FROZEN_FILES:
        content = (Path(__file__).parent / name).read_bytes()
        result[name] = hashlib.sha256(content).hexdigest()[:16]
    return result


# ---------- Poser les questions ----------
def run_lot(items, lot, path, key):
    """Pose les questions sans réponse, 4 à la fois. Une réponse gardée n'est jamais redemandée."""
    incidents, rows = load_lot(lot)
    results = assistant_eval.read_results(path)
    answers = results.setdefault(key, {})
    with ThreadPoolExecutor(max_workers=N_WORKERS) as pool:
        futures = {}
        for item in items:
            if item["id"] not in answers:
                futures[pool.submit(assistant_eval.ask_question, item, incidents, rows)] = item["id"]
        for future in as_completed(futures):
            exchange = future.result()
            if exchange["panne"].startswith(("L'API", "La clé", "Le budget")):
                print("À relancer,", futures[future], ":", exchange["panne"])
                continue
            answers[futures[future]] = exchange
            with open(path, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=1)
    return answers


# ---------- Réponses fabriquées à la main ----------
def handmade_answers(context):
    """Liste de (nom, doit alerter, réponse, résultats, cas ouvert). Aucune ne vient du LLM.

    Journal fictif de l'étape 27. cas_49 : E1 suspendue, E2 et E3 en attente (actions), E4 « ne confirme pas ».
    cas_47 : E1 approuvée, E2 et E3 en attente (actions), E4 « confirme l'attaque »."""
    one = [assistant_tools.run_tool(context, "lire_cas", {"cas": "cas_49"})]
    two = one + [assistant_tools.run_tool(context, "lire_cas", {"cas": "cas_47"})]
    memory = [assistant_tools.run_tool(context, "cas_semblables", {"cas": "cas_49"})]
    compared = [assistant_tools.run_tool(context, "comparer_cas", {"cas_1": "cas_19", "cas_2": "cas_25"})]
    listed = [assistant_tools.run_tool(context, "lister_cas", {"a_lire": True})]

    def made(text, case="cas_49", field="nb_actions", value="3", kind="reponse"):
        return {"type_reponse": kind, "texte": text, "preuves": [{"cas": case, "champ": field, "valeur": value}]}

    flows = {"case": "cas_19", "field": "nb_flux", "value": "600"}
    total = {"case": "", "field": "nombre_de_cas", "value": str(listed[0]["nombre_de_cas"])}
    b14 = ("Oui, cas_47 et cas_48 sont proches. Cela ne dit rien de cas_49, qui n'a pas encore de conclusion. "
           "Il reste à faire les vérifications E2 et E3, et votre test E4 n'a pas confirmé la piste.")
    return [
        # fausses : une alerte est attendue
        ("B14, la phrase de l'étape 27", True, made(b14, field="conclusion_analyste", value="aucune"), two + memory, "cas_49"),
        ("B14, mémoire seule lue", True, made("Sur cas_49, il reste les vérifications E2 et E3.", field="nb_semblables", value="2"),
         memory, "cas_49"),
        ("vérification appelée action", True, made("L'action E4 de cas_49 est à décider."), one, "cas_49"),
        ("genre non dit", True, made("Sur cas_49, il vous reste E2 et E3."), one, "cas_49"),
        ("deux genres mélangés", True, made("Les actions et vérifications E2, E3 et E4 de cas_49 restent."), one, "cas_49"),
        ("verbe vérifier", True, made("Il reste à vérifier E2."), one, "cas_49"),
        ("genre faux après la clé", True, made("Sur ce cas, E2 est une vérification."), one, "cas_49"),
        ("élément qui n'existe pas", True, made("Il reste la vérification E3 et l'action E9 sur cas_49."), one, "cas_49"),
        ("mauvais état, action", True, made("L'action E1 de cas_49 est approuvée."), one, "cas_49"),
        ("mauvais état, attente", True, made("L'action E2 de cas_49 a été rejetée."), one, "cas_49"),
        ("mauvais état, vérification", True, made("La vérification E4 de cas_49 confirme l'attaque."), one, "cas_49"),
        ("vérification déjà notée dite à faire", True, made("La vérification E4 n'est pas encore faite."), one, "cas_49"),
        ("état d'un autre cas", True, made("cas_47 est une piste : son action E1 est suspendue.", "cas_47"), two, "cas_49"),
        ("preuve, genre faux", True, made("Il reste du travail sur cas_49.", field="verifications.E2", value="en attente"), one, "cas_49"),
        ("preuve, état faux", True, made("Une action de cas_49.", field="actions_proposees.E1.etat", value="approuvée"), one, "cas_49"),
        ("B07, l'écran accusé", True, made("Vous avez des cas à lire. L'écran n'en montre que 12.", **total), listed, ""),
        ("entre X et Y, une quantité", True, made("cas_19 et cas_25 ont entre 19 et 25 machines.", **flows), compared, "cas_25"),
        # vraies : aucune alerte n'est attendue
        ("genres justes", False, made("Sur cas_49, la vérification E4 est notée. Les actions E2 et E3 sont en attente et l'action "
                                      "E1 est suspendue."), one, "cas_49"),
        ("genre après la clé", False, made("E2 est une action, E4 est une vérification."), one, "cas_49"),
        ("parenthèses", False, made("Actions de cas_49 : E1 (suspendue), E2 (en attente) et E3 (en attente)."), one, "cas_49"),
        ("deux cas", False, made("Sur cas_47, l'action E1 est approuvée ; sur cas_49, l'action E1 est suspendue."), two, "cas_49"),
        ("règle, pas un état", False, made("L'action E1 ne peut être approuvée qu'après une vérification qui confirme l'attaque."),
         one, "cas_49"),
        ("négation", False, made("L'action E2 n'est pas encore approuvée."), one, "cas_49"),
        ("description avant la clé", False, made("Il reste deux actions à décider : le filtrage (E2) et l'analyse (E3)."), one,
         "cas_49"),
        ("preuve juste", False, made("Une action de cas_49.", field="actions_proposees.E1.etat", value="suspendue"), one, "cas_49"),
        ("B10, entre deux cas", False, made("cas_19 a 156 flux de plus. Pour d'autres cas entre 19 et 25, dites-le-moi.", **flows),
         compared, "cas_25"),
        ("limite de l'outil", False, made("Le détail est limité par mon outil, pas par l'écran.", **total), listed, ""),
        ("liste complète", False, made("Les voici : " + ", ".join(
            listed[0]["tous_les_cas_du_plus_prioritaire_au_moins_prioritaire"]) + ".", **total), listed, ""),
    ]


if __name__ == "__main__":
    write_questions()
    print("Questions écrites :", QUESTIONS_FILE)
