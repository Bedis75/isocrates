"""Contrôle des éléments cités par l'assistant : E2 est-il une action ou une vérification, et dans quel état ?

Ajouté à l'étape 28. À l'étape 27, l'assistant avait appelé « vérifications » deux actions (question B14).
Pour chaque clé E1, E2... du texte, trois questions simples :
1. De quel cas parle la phrase ?      2. Quel genre dit-elle ?      3. Quel état dit-elle ?
Puis on compare aux données lues par les outils. Si le genre n'est pas dit clairement, on préfère avertir.
Limite : c'est une lecture par mots-clés, pas une compréhension de la phrase.
"""
import re

from isocrates.app.logic import ACTION, APPROVED, CHECK, CONFIRMS, DENIES, NOT_DONE, REJECTED, SUSPENDED

WAITING = "en attente"
CASE = r"\b[Cc]as[ _]?(?:n° ?)?(\d+)\b"
KEY = r"\bE\d+\b"
GROUP = KEY + r"(?:(?:\s*,\s*|\s*/\s*|\s+et\s+|\s+ou\s+|\s*,\s*et\s+)(?:l['’]|la |les )?" + KEY + r")*"   # « E1, E2 et E3 »
KIND_WORD = r"\b(v[ée]rifications?|v[ée]rifier|contr[ôo]les?|tests?|actions?)\b"
THIS_CASE = r"\b(?:ce cas|celui-ci)\b"

# Mots qui disent un état -> états réels possibles. L'ordre compte : une négation est lue avant le mot simple.
STATE_WORDS = [
    (r"pas (?:encore )?(?:été )?(?:approuvé|validé)", [WAITING, REJECTED, SUSPENDED]),
    (r"(?:ne |n['’])(?:l['’])?confirme\w* pas|n['’](?:a|ont) pas confirmé|non confirmé", [DENIES]),
    (r"pas (?:encore )?(?:été )?(?:faite|notée|remplie|décidée|traitée|rejetée)", [NOT_DONE, WAITING, SUSPENDED]),
    (r"en attente|\bà (?:faire|décider|approuver|traiter)|\breste|\brestant|\battend", [NOT_DONE, WAITING, SUSPENDED]),
    (r"suspendu", [SUSPENDED]),
    (r"approuvée", [APPROVED]),
    (r"rejetée", [REJECTED]),
    (r"confirme\w* l['’]attaque|\ba confirmé", [CONFIRMS]),
    (r"\b(?:déjà|est|sont|été) (?:faite|notée|terminée)", [CONFIRMS, DENIES]),
]
# « E1 ne peut être approuvée qu'après... » donne une règle, pas un état
RULE_WORDS = r"\b(?:peu[tx]|peuvent|pouvez|pourr\w+|doi\w+|devr\w+|avant d|pour (?:approuver|l['’]approuver)|il faut|si|tant qu|une fois)"


# ---------- Ce que disent les données ----------
def elements_read(results):
    """{cas: {clé: {"genre": ..., "etat": ...}}}, seulement pour les cas lus. Le dernier résultat lu gagne."""
    found = {}

    def walk(value, case):
        if isinstance(value, dict):
            case = value.get("cas", case)
            if "cle" in value and "genre" in value and "etat" in value:
                found.setdefault(case, {})[value["cle"]] = {"genre": value["genre"], "etat": value["etat"]}
            for item in value.values():
                walk(item, case)
        elif isinstance(value, list):
            for item in value:
                walk(item, case)

    walk(results, "")
    return found


# ---------- Ce que dit le texte ----------
def split_sentences(text):
    """Phrases séparées par un point, un point-virgule ou un retour à la ligne. « T1499.002 » n'est pas coupé."""
    return [part for part in re.split(r"(?<=[.;!?])\s+|\n", text) if part.strip() != ""]


def case_names(text):
    return ["cas_" + digits.zfill(2) for digits in re.findall(CASE, text)]


def cases_of_group(sentence, start, end, earlier_case, open_case, elements):
    """Cas dont parle un groupe de clés. Plusieurs réponses = ambigu : elles seront toutes contrôlées."""
    attached = re.match(r"\s*\)?\s*(?:de|du|sur|dans|pour) (?:le )?" + CASE, sentence[end:])   # « E1 de cas_52 »
    if attached:
        return ["cas_" + attached.group(1).zfill(2)]
    before = case_names(sentence[:start])
    if len(before) > 0:
        return [before[-1]]
    after = case_names(sentence[end:])
    if len(after) > 0:
        return [after[0]]
    if re.search(THIS_CASE, sentence, flags=re.IGNORECASE) and open_case != "":
        return [open_case]
    # Aucun cas dans la phrase : le dernier cité, ou celui ouvert à l'écran. On ne garde que ceux dont les éléments ont été lus
    candidates = []
    for case in [earlier_case, open_case]:
        if case in elements and case not in candidates:
            candidates.append(case)
    return candidates or [earlier_case or open_case]


def kind_of_word(word):
    return ACTION if word.lower().startswith("action") else CHECK


def clause_limits(sentence, start, end):
    """Début et fin du morceau de phrase, entre deux virgules, qui contient le groupe."""
    left = max(sentence.rfind(",", 0, start), sentence.rfind(";", 0, start)) + 1
    right = sentence.find(",", end)
    if right == -1:
        right = len(sentence)
    return left, right


def said_kind(sentence, start, end):
    """Genre dit par la phrase : action, vérification, ou texte vide si elle ne le dit pas."""
    # « E2 est une action », « E2 (action) » : le plus sûr
    after = re.match(r"\s*[,(:]?\s*(?:est|sont|reste\w*)?\s*(?:bien )?(?:une |des |deux |l['’])?" + KIND_WORD, sentence[end:],
                     flags=re.IGNORECASE)
    if after:
        return kind_of_word(after.group(1))
    left, _ = clause_limits(sentence, start, end)
    for text in [sentence[left:start], sentence[:start]]:   # le mot le plus proche avant, d'abord entre virgules
        words = re.findall(KIND_WORD, text, flags=re.IGNORECASE)
        if len(words) > 0:
            return kind_of_word(words[-1])
    return ""


def states_in(text):
    """États possibles d'après les mots du texte (liste vide : aucun état dit)."""
    if re.search(RULE_WORDS, text, flags=re.IGNORECASE):
        return []
    allowed = []
    for pattern, states in STATE_WORDS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            allowed = allowed + states
            text = re.sub(pattern, " ", text, flags=re.IGNORECASE)   # « pas approuvée » ne compte pas aussi comme « approuvée »
    return allowed


def said_states(sentence, start, end, previous_end, next_start):
    """États dits pour ce groupe. On regarde la parenthèse, puis après, puis avant, puis l'annonce avant « : »."""
    left, right = clause_limits(sentence, start, end)
    places = [sentence[end:min(right, next_start)], sentence[max(left, previous_end):start]]
    parenthesis = re.match(r"\s*\(([^)]*)\)", sentence[end:])
    if parenthesis:
        places.insert(0, parenthesis.group(1))
    if re.search(r"\b(?:puis|ensuite|désormais|d['’]abord)\b", sentence[end:next_start]):
        places = [sentence[end:next_start]]   # « noté confirme, puis ne confirme pas » : plusieurs états, dans l'ordre du temps
    colon = sentence.rfind(":", 0, start)
    if colon != -1:
        places.append(sentence[:colon])
    for place in places:
        states = states_in(place)
        if len(states) > 0:
            return states
    return []


# ---------- Comparaison ----------
def check_one(case, key, kind, states, elements):
    """Problème pour une clé (texte vide si tout va bien)."""
    if case not in elements:
        if len(elements) == 0 or case == "":
            return ""   # aucun cas lu, par exemple un refus : check_answer contrôle déjà l'identifiant
        return "élément cité sans avoir lu son cas : " + key + " de " + case
    if key not in elements[case]:
        return key + " n'existe pas dans " + case
    real = elements[case][key]
    name = key + " de " + case
    article = "une action" if real["genre"] == ACTION else "une vérification"
    if kind == "":
        return "genre non précisé : " + name + " est " + article
    if kind != real["genre"]:
        return "genre faux : " + name + " est " + article + ", pas " + ("une vérification" if real["genre"] == ACTION else "une action")
    if len(states) > 0 and real["etat"] not in states:
        return "état à vérifier : " + name + " est « " + real["etat"] + " »"
    return ""


def check_elements(text, results, open_case=""):
    """Contrôle toutes les clés E1, E2... d'un texte. Renvoie la liste des problèmes, sans répétition."""
    elements = elements_read(results)
    problems = []
    named = set()   # (cas, clé) dont le genre juste a déjà été dit : inutile de le répéter ensuite
    earlier_case = ""
    for sentence in split_sentences(text):
        groups = list(re.finditer(GROUP, sentence))
        for position, group in enumerate(groups):
            start, end = group.span()
            previous_end = groups[position - 1].end() if position > 0 else 0
            next_start = groups[position + 1].start() if position + 1 < len(groups) else len(sentence)
            kind = said_kind(sentence, start, end)
            states = said_states(sentence, start, end, previous_end, next_start)
            for case in cases_of_group(sentence, start, end, earlier_case, open_case, elements):
                for key in re.findall(KEY, group.group(0)):
                    known_kind = kind
                    if kind == "" and (case, key) in named:
                        known_kind = elements[case][key]["genre"]
                    problem = check_one(case, key, known_kind, states, elements)
                    if kind != "" and case in elements and elements[case].get(key, {}).get("genre") == kind:
                        named.add((case, key))
                    if problem != "" and problem not in problems:
                        problems.append(problem)
        if len(case_names(sentence)) > 0:
            earlier_case = case_names(sentence)[-1]
    return problems


def check_element_evidence(evidence, results):
    """La même chose dans une preuve : champ « verifications.E2 », valeur « suspendue »... Texte vide si tout va bien."""
    elements = elements_read(results)
    names = case_names(evidence["cas"])
    line = evidence["champ"] + " : " + evidence["valeur"]
    if len(names) != 1 or names[0] not in elements:
        return ""
    has_check = re.search(r"v[ée]rification", evidence["champ"], flags=re.IGNORECASE) is not None
    has_action = "action" in evidence["champ"].lower()
    if has_check == has_action:
        return ""   # le champ ne dit pas le genre, ou nomme les deux
    kind = ACTION if has_action else CHECK
    for key in re.findall(KEY, line):
        real = elements[names[0]].get(key)
        if real is None:
            return key + " n'existe pas dans " + names[0]
        if real["genre"] != kind:
            return check_one(names[0], key, kind, [], elements)
        every_state = [APPROVED, REJECTED, SUSPENDED, WAITING, CONFIRMS, DENIES, NOT_DONE]
        if evidence["valeur"].strip() in every_state and evidence["valeur"].strip() != real["etat"]:
            return "état à vérifier : " + key + " de " + names[0] + " est « " + real["etat"] + " »"
    return ""


def element_reminders(text, results, open_case=""):
    """Rappel écrit par le code : le vrai genre et le vrai état, dès que la réponse cite une clé."""
    elements = elements_read(results)
    if re.search(KEY, text) is None:
        return []
    reminders = []
    for case in dict.fromkeys(case_names(text) + [open_case]):   # chaque cas une seule fois, dans l'ordre
        if case not in elements:
            continue
        parts = []
        for kind, title in [(CHECK, "vérifications"), (ACTION, "actions")]:
            names = [key + " (" + e["etat"] + ")" for key, e in elements[case].items() if e["genre"] == kind]
            parts.append(title + " " + (", ".join(names) or "aucune"))
        reminders.append(case + " : " + " ; ".join(parts) + ".")
    return reminders
