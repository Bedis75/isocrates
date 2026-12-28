"""Trois façons de trouver la technique ATT&CK d'un incident (comparées dans le notebook 07).

A : le LLM seul, sans fiche.
B : recherche hybride + rerank, 5 fiches, puis choix du LLM.
C : le LLM reformule l'incident, recherche BM25 + vecteurs sans rerank, 20 fiches, puis choix du LLM.

La consigne et le format de réponse sont les mêmes pour les trois : seules les fiches changent.
"""
from isocrates.agents.llm import call_llm
from isocrates.rag.config import TECHNIQUE
from isocrates.rag.retriever import get_by_id, search, search_without_rerank

UNCERTAIN = "incertain"
N_FICHES_B = 5
N_FICHES_C = 20
SHORT_WORDS = 40   # longueur de la courte description dans C

CHOICE_PROMPT = """You are a SOC analyst. You read the description of a network incident and you name the MITRE ATT&CK Enterprise technique that best explains it.

Reference sheets from a search may be given. They can be incomplete or off topic, so judge them against the facts of the incident.

Answer with one single ID: the sub-technique (for example T1234.001) when the facts support it, otherwise the technique (for example T1234).
Answer "incertain" when the facts are not enough to tell an attack from normal activity."""

REWRITE_PROMPT = """You prepare a search in the MITRE ATT&CK Enterprise knowledge base. You read the description of a network incident.

Write one search query in English, 15 to 40 words, that describes the possible adversary behaviour in the vocabulary of ATT&CK: the goal of the adversary, the method, the protocol or service. Leave out the numbers and addresses of the incident. Do not write any technique ID."""


def full_fiches_text(results):
    """Fiches de B : identifiant et passage trouvé (le passage commence par le nom de la fiche)."""
    lines = []
    for result in results:
        lines.append(result["doc_id"] + " - " + result["text"])
    return "\n\n".join(lines)


def short_fiches_text(results):
    """Fiches de C : identifiant, nom et début de la description."""
    lines = []
    for result in results:
        words = get_by_id(result["doc_id"])["text"].split()
        lines.append(result["doc_id"] + " - " + result["name"] + ". " + " ".join(words[:SHORT_WORDS]))
    return "\n".join(lines)


def choose(question, fiches_text):
    """Demande au LLM un identifiant ou « incertain »."""
    user = "Incident:\n" + question + "\n\nReference sheets:\n" + fiches_text
    return call_llm(CHOICE_PROMPT, user, "answer")


def make_result(calls, results, query=""):
    """Rassemble la réponse, les fiches données au LLM, et le total des appels."""
    fiche_ids = []
    for result in results:
        fiche_ids.append(result["doc_id"])
    total = {"input_tokens": 0, "output_tokens": 0, "cost": 0.0, "seconds": 0.0}
    for call in calls:
        for key in total:
            total[key] += call[key]
    last_call = calls[-1]   # le dernier appel est toujours le choix
    total["answer"] = last_call["value"].strip()
    total["stop_reason"] = last_call["stop_reason"]
    total["fiches"] = fiche_ids
    total["query"] = query
    return total


def method_a(question):
    """LLM seul."""
    return make_result([choose(question, "none")], [])


def method_b(question):
    """Hybride + rerank, 5 fiches."""
    results = search(question, TECHNIQUE, N_FICHES_B)
    return make_result([choose(question, full_fiches_text(results))], results)


def method_c(question):
    """Reformulation, fusion sans rerank, 20 fiches."""
    rewrite = call_llm(REWRITE_PROMPT, "Incident:\n" + question, "query")
    query = rewrite["value"]
    if query == "":
        query = question   # si le LLM refuse de reformuler, on cherche avec la question
    results = search_without_rerank(query, TECHNIQUE, N_FICHES_C)
    return make_result([rewrite, choose(question, short_fiches_text(results))], results, query)


def judge(answer, expected):
    """Classe une réponse : « exacte », « parente », « incertain à tort » ou « erreur ».

    « exacte » et « parente » sont toutes les deux de bonnes réponses. « parente » : la réponse est la
    technique parente d'une sous-technique attendue (T1110 quand T1110.003 est attendue)."""
    if answer in expected:
        for expected_id in expected:
            if expected_id.startswith(answer + "."):
                return "parente"
        return "exacte"
    if answer == UNCERTAIN:
        return "incertain à tort"
    return "erreur"
