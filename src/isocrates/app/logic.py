"""Règles de l'interface : lecture du rejeu, journal des décisions, contrôle « à confirmer avant ».

Aucun affichage ici, aucun appel au LLM, aucune action exécutée : ce fichier note seulement des décisions.
"""
import json
import os
import re
from datetime import datetime
from pathlib import Path

from isocrates.ml.data import ROOT

APP_DIR = ROOT / "data" / "app"                   # ignoré par Git
REPLAY_FILE = APP_DIR / "rejeu.json"              # écrit par prepare_replay.py
REAL_JOURNAL_FILE = APP_DIR / "decisions.jsonl"   # le vrai journal de l'analyste, une décision par ligne
# Pour une démonstration : ISOCRATES_JOURNAL=un_autre_fichier. Le vrai journal n'est alors ni lu ni modifié.
JOURNAL_FILE = Path(os.environ.get("ISOCRATES_JOURNAL", REAL_JOURNAL_FILE))

# Ce que l'analyste peut décider : trois genres de lignes dans le journal
ACTION = "action"
CHECK = "vérification"
CONCLUSION = "conclusion"

APPROVED = "approuvée"
REJECTED = "rejetée"
CONFIRMS = "confirme l'attaque"
DENIES = "ne confirme pas"
NOT_DONE = "pas encore faite"
FALSE_ALERT = "fausse alerte"
CONCLUSIONS = ["attaque", FALSE_ALERT, "à surveiller"]
CHOICES = {ACTION: [APPROVED, REJECTED], CHECK: [CONFIRMS, DENIES, NOT_DONE], CONCLUSION: CONCLUSIONS}

# État calculé, jamais écrit dans le journal : approbation qui n'est plus soutenue par une vérification,
# ou contredite par une conclusion « fausse alerte »
SUSPENDED = "suspendue"

# Qui a proposé un élément
BY_AGENTS = "agents"
BY_CODE = "code"

# Filtres de la liste
TO_READ = "À lire"
DONE = "Traités"
DISCARDED = "Fausses alertes écartées"
ALL = "Tous"
FILTERS = [TO_READ, DONE, DISCARDED, ALL]

FIELDS = ["heure", "incident", "genre", "cle", "action", "choix", "commentaire"]


class DecisionRefused(Exception):
    """Une règle interdit cette décision. Rien n'est écrit dans le journal."""


def questions_file():
    """Journal des questions posées à l'assistant. Une démonstration a le sien, pour ne pas mélanger."""
    if JOURNAL_FILE == REAL_JOURNAL_FILE:
        return APP_DIR / "questions.jsonl"
    return JOURNAL_FILE.with_name("questions_" + JOURNAL_FILE.name)


# ---------- Rejeu ----------
def load_replay():
    """Les incidents préparés, dans l'ordre de leur heure de début."""
    with open(REPLAY_FILE, encoding="utf-8") as f:
        return json.load(f)


def neutral_numbers(incidents):
    """Numéro montré à l'écran pour chaque incident : {"incident_35": "cas_12", ...}."""
    numbers = {}
    for incident in incidents:
        numbers[incident["id"]] = incident["numero"]
    return numbers


def hide_ids(text, numbers):
    """Remplace chaque identifiant d'origine par son numéro neutre. Certains rapports du LLM citent l'identifiant.

    Pourquoi : les incidents 101 à 120 sont tous sans attaque, leur numéro donnerait donc la réponse."""
    def neutral(match):
        return numbers.get(match.group(0), "cas inconnu")
    return re.sub(r"incident_\d+", neutral, text)


def find_element(incident, key):
    """La vérification ou l'action qui porte cette clé (None si elle n'existe pas)."""
    for element in incident["elements"]:
        if element["cle"] == key:
            return element
    return None


# ---------- Journal ----------
def is_valid_row(row):
    """Vrai si une ligne du journal a tous ses champs et un choix connu."""
    if not isinstance(row, dict):
        return False
    for field in FIELDS:
        if not isinstance(row.get(field), str):
            return False
    return row["genre"] in CHOICES and row["choix"] in CHOICES[row["genre"]]


def read_journal(path=None):
    """Relit tout le journal. Renvoie (décisions valides, nombre de lignes abîmées).

    path : un autre journal, par exemple le journal fictif des essais. Rien : le journal de l'interface.
    Une ligne abîmée est ignorée et comptée, jamais effacée."""
    if path is None:
        path = JOURNAL_FILE
    rows = []
    n_damaged = 0
    if not path.exists():
        return rows, n_damaged
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip() == "":
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                row = None
            if is_valid_row(row):
                rows.append(row)
            else:
                n_damaged += 1
    return rows, n_damaged


def last_line_is_cut():
    """Vrai si le journal ne finit pas par un retour à la ligne (écriture interrompue, par exemple)."""
    if not JOURNAL_FILE.exists() or JOURNAL_FILE.stat().st_size == 0:
        return False
    with open(JOURNAL_FILE, "rb") as f:
        f.seek(-1, os.SEEK_END)   # le dernier octet
        return f.read(1) != b"\n"


def append_row(row):
    """Ajoute une ligne à la fin. Le mode « a » ne peut ni effacer ni modifier les lignes déjà écrites."""
    JOURNAL_FILE.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(row, ensure_ascii=False) + "\n"
    if last_line_is_cut():
        text = "\n" + text   # sinon la nouvelle décision serait collée à la ligne abîmée
    with open(JOURNAL_FILE, "a", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())   # sur le disque tout de suite, même si l'ordinateur s'arrête


# ---------- État d'un incident ----------
def has_confirmed_check(incident, choices):
    """Vrai si au moins une vérification de l'incident « confirme l'attaque »."""
    for element in incident["elements"]:
        if element["genre"] == CHECK and choices.get(element["cle"]) == CONFIRMS:
            return True
    return False


def approval_problem(incident, choices, conclusion):
    """Pourquoi une action « à confirmer avant » ne peut pas être approuvée maintenant (texte vide si elle peut l'être)."""
    if conclusion == FALSE_ALERT:
        return "l'incident est conclu « fausse alerte ». Si c'est bien une attaque, il faut d'abord changer la conclusion."
    if not has_confirmed_check(incident, choices):
        return "il faut d'abord une vérification marquée « confirme l'attaque »."
    return ""


def compute_state(incident, rows):
    """Rejoue les décisions d'un incident, dans l'ordre. Renvoie {"choix": {cle: choix}, "conclusion": texte}.

    Dès qu'aucune vérification ne confirme plus l'attaque, ou que la conclusion devient « fausse alerte »,
    les actions à confirmer déjà approuvées deviennent « suspendue ». Elles le restent même si la vérification
    ou la conclusion change encore : l'analyste doit les approuver une deuxième fois."""
    choices = {}
    conclusion = ""
    for row in rows:
        if row["incident"] != incident["id"]:
            continue
        if row["genre"] == CONCLUSION:
            conclusion = row["choix"]
        else:
            element = find_element(incident, row["cle"])
            if element is None or element["genre"] != row["genre"] or element["explication"] != row["action"]:
                continue   # le rejeu a changé depuis : une approbation ne doit pas passer à une autre action
            choices[row["cle"]] = row["choix"]
        if approval_problem(incident, choices, conclusion) != "":
            for other in incident["elements"]:
                if other["a_confirmer"] and choices.get(other["cle"]) == APPROVED:
                    choices[other["cle"]] = SUSPENDED
    return {"choix": choices, "conclusion": conclusion}


def record_decision(incident, kind, key, choice, comment=""):
    """Le seul chemin pour enregistrer une décision. Toutes les règles sont contrôlées ici.

    key : clé de l'élément (« E1 », « E2 »...), ou texte vide pour une conclusion.
    Lève DecisionRefused si une règle l'interdit. Rien n'est exécuté : une ligne est écrite."""
    if kind not in CHOICES or choice not in CHOICES[kind]:
        raise DecisionRefused("Choix inconnu : " + str(choice))

    text = "Conclusion sur l'incident"
    if kind != CONCLUSION:
        element = find_element(incident, key)
        if element is None or element["genre"] != kind:
            raise DecisionRefused("Élément inconnu pour cet incident : " + str(key))
        text = element["explication"]
        if choice == APPROVED and element["a_confirmer"]:
            rows, _ = read_journal()   # relu ici : l'écran peut être en retard sur le journal
            state = compute_state(incident, rows)
            problem = approval_problem(incident, state["choix"], state["conclusion"])
            if problem != "":
                raise DecisionRefused("Action à confirmer avant : " + problem)

    row = {"heure": datetime.now().astimezone().isoformat(timespec="seconds"), "incident": incident["id"],
           "genre": kind, "cle": key, "action": text, "choix": choice, "commentaire": comment.strip()}
    append_row(row)
    return row


# ---------- Liste des incidents ----------
def matches_filter(incident, state, filter_name):
    """Vrai si l'incident doit être montré avec ce filtre. « Traité » = l'analyste a donné sa conclusion."""
    to_read = incident["rapport"]["a_lire_par_analyste"]
    done = state["conclusion"] != ""
    if filter_name == TO_READ:
        return to_read and not done
    if filter_name == DONE:
        return done
    if filter_name == DISCARDED:
        return not to_read   # toujours consultables, même après une conclusion
    return True


def sort_by_priority(incidents):
    """Le plus petit rang d'abord. À rang égal, l'ordre d'arrivée est gardé."""
    def rank(incident):
        return incident["rang"]
    return sorted(incidents, key=rank)
