"""Répéter l'Enquêteur v4 sur les mêmes incidents, avec une limite de dépense (notebook 09).

- Un dossier de cache par répétition : la demande envoyée reste exactement la même, mais la réponse est nouvelle.
- Plusieurs incidents sont traités en même temps. Le total dépensé est dans un fichier, lu puis réécrit :
  un verrou empêche deux écritures en même temps, sinon un appel pourrait être oublié.
- llm.py n'est pas modifié. Trois de ses éléments sont remplacés pendant la mesure, puis remis en place.
"""
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import anthropic

from isocrates.agents import llm
from isocrates.agents.config import CACHE_DIR, MAX_TOKENS
from isocrates.agents.investigator import ATTACK, FALSE_ALERT, UNCERTAIN
from isocrates.agents.investigator_v4 import investigate_v4

REPEAT_DIR = CACHE_DIR.parent / "llm_v4_repetitions"   # dans cache/, donc ignoré par Git
N_WORKERS = 5    # incidents traités en même temps
MAX_TRIES = 3    # essais par incident si l'API est en panne


def repetition_dir(number, hidden=False):
    """Dossier de cache d'une répétition. La n° 1 est la réponse déjà gardée dans le cache habituel.

    hidden=True : étiquette du RF cachée. Dossiers séparés, pour compter les dépenses des deux mesures à part."""
    if number == 1:
        return CACHE_DIR
    if hidden:
        return REPEAT_DIR / ("cachee_" + str(number).zfill(2))
    return REPEAT_DIR / ("rep_" + str(number).zfill(2))


class SpendingGuard:
    """Contrôle la dépense de l'étape, même avec plusieurs appels en même temps.

    Avant un appel, on réserve son coût le pire. Après, on le remplace par le vrai coût.
    S'utilise avec « with » : llm.py retrouve ses fonctions d'origine à la fin."""

    def __init__(self, total_before, stop):
        self.total_before = total_before   # total du projet avant l'étape
        self.stop = stop                   # dépense maximale de l'étape
        self.lock = threading.Lock()
        self.reserved = {}                 # numéro du thread -> coût réservé pour son appel en cours

    def __enter__(self):
        self.old_check = llm.check_budget
        self.old_add = llm.add_spending
        self.old_cache = llm.CACHE_DIR
        llm.check_budget = self.check_budget
        llm.add_spending = self.add_spending
        return self

    def __exit__(self, *error):
        llm.check_budget = self.old_check
        llm.add_spending = self.old_add
        llm.CACHE_DIR = self.old_cache

    def spent(self):
        """Dépense de l'étape jusqu'ici."""
        return llm.read_spending()["total_dollars"] - self.total_before

    def check_budget(self, prompt_length):
        """Refuse l'appel si la dépense de l'étape peut dépasser la limite."""
        worst_cost = llm.compute_cost(prompt_length, MAX_TOKENS)
        with self.lock:
            self.old_check(prompt_length)   # la limite du projet reste contrôlée aussi
            if self.spent() + sum(self.reserved.values()) + worst_cost > self.stop:
                raise llm.BudgetError("Arrêt : la dépense de l'étape approche " + str(self.stop) + " $.")
            self.reserved[threading.get_ident()] = worst_cost

    def add_spending(self, input_tokens, output_tokens):
        """Ajoute le vrai coût au total du projet, un seul thread à la fois."""
        with self.lock:
            self.old_add(input_tokens, output_tokens)
            self.reserved.pop(threading.get_ident(), None)

    def release(self):
        """Annule la réservation d'un appel qui a échoué."""
        with self.lock:
            self.reserved.pop(threading.get_ident(), None)


def investigate_with_retry(incident_id, guard):
    """Une enquête. Si l'API est en panne, on relance : les tours déjà payés sont relus dans le cache."""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return investigate_v4(incident_id)
        except anthropic.APIError as error:
            print("Panne de l'API,", incident_id, "essai", attempt, ":", type(error).__name__)
            if attempt == MAX_TRIES:
                raise
        finally:
            guard.release()


def run_repetition(number, incident_ids, guard, hidden=False, n_workers=N_WORKERS):
    """Toutes les enquêtes d'une répétition. Renvoie {incident: compte rendu}. À utiliser dans « with guard ».

    hidden choisit seulement le dossier : c'est le notebook qui cache l'étiquette dans les données."""
    llm.CACHE_DIR = repetition_dir(number, hidden)   # les répétitions passent l'une après l'autre : ce dossier est fixe ici
    reports = {}
    with ThreadPoolExecutor(max_workers=n_workers) as pool:
        futures = {}
        for incident_id in incident_ids:
            futures[incident_id] = pool.submit(investigate_with_retry, incident_id, guard)
        for incident_id, future in futures.items():
            reports[incident_id] = future.result()
    return reports


def folder_cost(folder):
    """Somme des coûts et nombre des réponses gardées dans un dossier de cache."""
    cost = 0.0
    n_answers = 0
    for path in folder.glob("*.json"):
        with open(path, encoding="utf-8") as f:
            cost += json.load(f)["cost"]
        n_answers += 1
    return cost, n_answers


def vote(decisions):
    """La décision donnée par plus de la moitié des réponses, sinon « incertain »."""
    for decision in [FALSE_ALERT, ATTACK]:
        if decisions.count(decision) > len(decisions) / 2:
            return decision
    return UNCERTAIN


def cautious(decisions):
    """Règle prudente : « fausse alerte » seulement si TOUTES les réponses le disent."""
    if decisions.count(FALSE_ALERT) == len(decisions):
        return FALSE_ALERT
    if decisions.count(ATTACK) > len(decisions) / 2:
        return ATTACK
    return UNCERTAIN
