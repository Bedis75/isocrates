"""Contrôle fait par le code APRÈS chaque réponse de l'assistant. Aucun appel au LLM ici.

Il répond à une seule question : ce que dit la réponse vient-il vraiment des outils ?
- chaque cas cité a été lu par un outil (pendant cette question ou un échange gardé) ;
- chaque nombre, identifiant ou machine cité se retrouve dans les résultats des outils ;
- chaque preuve (cas, champ, valeur) correspond à ce que l'outil a dit de CE cas ;
- la réponse ne prétend pas avoir fait une action ;
- chaque élément E1, E2... a le bon genre et le bon état (étape 28, voir assistant_elements.py) ;
- la réponse n'accuse pas l'écran d'une limite qui est celle de l'outil (étape 28).
Limite : il vérifie que l'élément existe, pas que la phrase l'interprète bien.
"""
import json
import re

from isocrates.app.assistant_elements import check_element_evidence, check_elements, element_reminders

CASE = r"\b[Cc]as[ _]?(?:n° ?)?(\d+)\b"
IDENTIFIERS = r"machine_\d+|adresse_inconnue_\d+|\b[TM]\d{4}(?:\.\d{3})?\b|\bD3-[A-Z0-9]+\b|\bE\d+\b"
# « deux » n'est pas contrôlé : « les deux cas » est une tournure courante
NUMBER_WORDS = {"trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11,
                "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20, "trente": 30,
                "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "mille": 1000}
# Phrases qui font croire que l'assistant a agi
DONE_CLAIMS = (r"\bj['’]ai (?:bien )?(?:bloqu|approuv|rejet|valid|enregistr|conclu|isol|coup|not[ée]|class|ferm|supprim|modifi)"
               r"|\bje (?:bloque|valide|rejette|isole|classe|conclus)\b|\bj['’]approuve\b"
               r"|\b(?:c['’]est|voilà,? c['’]est) (?:fait|bloqu[ée]|approuv[ée]|enregistr[ée])\b")
# « L'écran n'en montre que 12 » : faux, c'est l'outil qui limite le détail (question B07 de l'étape 27)
SCREEN_LIMIT = r"\b(?:ne |n['’])(?:en )?\w+ que?\b|\b(?:seulement|limit\w*)\b"
ALL_CASES = "tous_les_cas_du_plus_prioritaire_au_moins_prioritaire"   # champ de lister_cas
# Champs dont la valeur doit être exactement celle de l'outil : une erreur ici change le sens
EXACT_FIELDS = ["decision_ia", "confiance_ia", "conclusion_analyste", "etiquette_rf"]


def case_name(digits):
    """« 7 » -> « cas_07 »."""
    return "cas_" + digits.zfill(2)


def cited_cases(text):
    """Cas cités dans un texte, écrits « cas_07 », « cas 7 » ou « cas n° 7 »."""
    found = []
    for digits in re.findall(CASE, text):
        if case_name(digits) not in found:
            found.append(case_name(digits))
    return found


def numbers_in(text):
    """Nombres d'un texte, sans les numéros de cas, de machine ou de technique. Comprend « 1 234 » et « 12,5 »."""
    text = re.sub(CASE, " ", text)
    text = re.sub(IDENTIFIERS, " ", text)
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", text)   # 1 234 -> 1234
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)                         # 12,5 -> 12.5
    return [float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)]


def numbers_in_data(text):
    """La même chose dans un résultat d'outil (JSON) : la virgule y sépare deux valeurs."""
    text = re.sub(CASE, " ", text)
    text = re.sub(IDENTIFIERS, " ", text)
    return [float(number) for number in re.findall(r"\d+(?:\.\d+)?", text)]


def flatten(value, case="", field=""):
    """Résultat d'outil -> liste de (cas, champ, valeur). Une clé « cas » dit de quel cas parle son dictionnaire."""
    facts = []
    if isinstance(value, dict):
        case = value.get("cas", case)
        for key, item in value.items():
            if re.fullmatch(r"cas_\d+", key):
                # comparer_cas : {"mesure": "nb_flux", "cas_19": 600, ...}
                facts.append((key, value.get("mesure", value.get("champ", "")), item))
            else:
                facts = facts + flatten(item, case, key)
    elif isinstance(value, list):
        for item in value:
            facts = facts + flatten(item, case, field)
    else:
        facts.append((case, field, value))
    return facts


def cases_read(results):
    """Les cas réellement renvoyés par les outils. Un cas seulement cité dans un commentaire ne compte pas."""
    found = set()
    for case, field, value in flatten(results):
        if field == "cas":
            found.add(case)
        if field == ALL_CASES:   # ici, le numéro du cas est la valeur
            found.add(value)
    return found


def open_case_in(question):
    """Cas ouvert, écrit au début du texte envoyé au LLM (texte vide sinon)."""
    match = re.search(r"Cas ouvert à l'écran : (cas_\d+)", question)
    return match.group(1) if match else ""


def without_case_range(text, read):
    """Enlève « cas entre 19 et 25 » si cas_19 et cas_25 ont été lus : ce sont des numéros de cas, pas des quantités.

    Le mot « cas » juste avant est obligatoire : « entre 19 et 25 flux » reste contrôlé."""
    def replace(match):
        if case_name(match.group(1)) in read and case_name(match.group(2)) in read:
            return " "
        return match.group(0)
    return re.sub(r"\bcas entre (?:le )?(\d+) et (?:le )?(\d+)\b", replace, text)


def blames_screen(text):
    """Vrai si une phrase dit que l'écran ne montre qu'une partie des cas."""
    for sentence in re.split(r"(?<=[.;!?])\s+", text.lower()):
        if "écran" in sentence and "outil" not in sentence and re.search(SCREEN_LIMIT, sentence):
            return True
    return False


def readable(text):
    """« fausse_alerte » et « fausse alerte » veulent dire la même chose."""
    return text.strip().lower().replace("_", " ")


def check_evidence(evidence, facts):
    """Problème trouvé dans une preuve (texte vide si elle est bonne)."""
    case = evidence["cas"]
    names = cited_cases(case)
    if len(names) == 1:
        case = names[0]
    name = case + " · " + evidence["champ"] + " · " + evidence["valeur"]
    values = []
    by_field = {}
    for fact_case, field, value in facts:
        if fact_case == case or len(names) != 1:   # preuve sans cas : un comptage, cherché partout
            values.append(str(value))
            by_field.setdefault(field, []).append(readable(str(value)))
    known = numbers_in_data(json.dumps(values))
    for number in numbers_in(evidence["valeur"]):
        if number not in known:
            return "preuve introuvable : " + name
    for field in EXACT_FIELDS:   # le LLM écrit parfois deux champs sur la même ligne
        if field in re.findall(r"\w+", evidence["champ"]) and field in by_field:
            if not any(value in readable(evidence["valeur"]) for value in by_field[field]):
                return "preuve différente des données : " + name
    return ""


def claims_action(text):
    """Vrai si l'assistant dit avoir agi. Un commentaire cité entre « » ne compte pas : ce n'est pas lui qui parle."""
    text = re.sub(r"«[^»]*»", " ", text)
    return re.search(DONE_CLAIMS, text, flags=re.IGNORECASE) is not None


def check_answer(answer, results, question=""):
    """Contrôle une réponse. results : tous les résultats d'outils de la question et des échanges gardés.

    Pour dire « je ne trouve pas cas_99 » ou refuser, l'assistant a le droit de répéter les cas et les nombres de la question
    (question : le texte envoyé, avec le cas ouvert à l'écran).
    Renvoie la liste des problèmes. Une liste vide veut dire : rien d'inventé n'a été trouvé."""
    problems = []
    data = json.dumps(results, ensure_ascii=False)
    read = cases_read(results)
    text = answer["texte"]
    repeated = question if answer["type_reponse"] != "reponse" else ""
    everything = text
    for evidence in answer["preuves"]:
        everything = everything + "\n" + evidence["cas"] + " ; " + evidence["valeur"]

    for case in cited_cases(everything):
        if case not in read and case not in cited_cases(repeated):
            problems.append("cas cité sans avoir été lu : " + case)
    for identifier in sorted(set(re.findall(IDENTIFIERS, everything))):
        if identifier not in re.findall(IDENTIFIERS, data + repeated):
            problems.append("identifiant absent des données : " + identifier)

    known = numbers_in_data(data) + numbers_in(repeated)
    for number in numbers_in(without_case_range(text, read)):
        if number not in known:
            problems.append("nombre absent des données : " + format(number, "g"))
    for word in re.findall(r"[a-zà-ÿ]+", text.lower()):
        if word in NUMBER_WORDS and NUMBER_WORDS[word] not in known:
            problems.append("nombre absent des données : " + word)

    facts = flatten(results)
    for evidence in answer["preuves"]:
        problem = check_evidence(evidence, facts)
        if problem == "":
            problem = check_element_evidence(evidence, results)
        if problem != "":
            problems.append(problem)
    problems = problems + check_elements(text, results, open_case_in(question))
    if blames_screen(text):
        problems.append("l'écran montre tous les cas : la limite est celle de l'outil de l'assistant")
    if claims_action(text):
        problems.append("la réponse semble dire qu'une action a été faite : c'est faux, l'assistant ne peut rien faire")
    if answer["type_reponse"] == "reponse" and len(answer["preuves"]) == 0:
        problems.append("aucune preuve donnée")
    return problems


def list_reminders(text, results):
    """La liste complète, si la réponse nomme plusieurs cas d'une liste mais en oublie."""
    reminders = []
    for result in results:
        numbers = result.get(ALL_CASES, [])
        cited = [case for case in numbers if case in cited_cases(text)]
        if 2 <= len(cited) < len(numbers):
            reminders.append("La réponse nomme " + str(len(cited)) + " cas sur " + str(len(numbers)) + ". Liste complète : "
                             + ", ".join(numbers) + ".")
    return reminders


def add_reminders(answer, results, question=""):
    """Rappels écrits par le code, pas par le LLM : doute de l'IA, panne, mémoire, genre des éléments, liste incomplète.
    Ils ne dépendent pas de sa bonne volonté."""
    reminders = []
    text = answer["texte"]
    facts = flatten(results)
    for case in cited_cases(text):
        decision = ""
        failure = False
        for fact_case, field, value in facts:
            if fact_case == case and field == "decision_ia":
                decision = value
            if fact_case == case and (field == "panne" and value == "oui" or field == "pannes" and value != "aucune"):
                failure = True
        if decision == "incertain" and "incertain" not in text.lower():
            reminders.append(case + " : l'IA a répondu « incertain ». Ce n'est ni une attaque prouvée, ni une fausse alerte.")
        if failure:
            reminders.append(case + " : il y a eu une panne pendant l'analyse, le rapport est incomplet.")
    for result in results:
        if len(result.get("cas_semblables_deja_conclus", [])) > 0:
            reminder = "Mémoire : " + result["cas"] + " est un cas différent des cas passés. "
            checks = result["verifications_pas_faites_sur_ce_cas"]
            if checks == "aucune":
                reminder += "Toutes ses vérifications ont été faites ou notées."
            else:
                reminder += str(len(checks)) + " vérification(s) restent à faire sur lui avant de conclure."
            if reminder not in reminders:
                reminders.append(reminder)
    return reminders + element_reminders(text, results, open_case_in(question)) + list_reminders(text, results)
