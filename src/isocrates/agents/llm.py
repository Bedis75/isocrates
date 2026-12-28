"""Le seul fichier qui appelle l'API de Claude : cache sur disque et suivi du budget.

Idée du cache reprise de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/llm_client.py.
La clé API est lue dans .env par python-dotenv. Elle n'est jamais affichée ni enregistrée.
"""
import hashlib
import json
import time

import anthropic
from dotenv import load_dotenv

from isocrates.agents.config import (BUDGET_ASK, BUDGET_STOP, BUDGET_TOTAL, CACHE_DIR, EFFORT, MAX_TOKENS, MODEL,
                                     PRICE_INPUT, PRICE_OUTPUT, SPENDING_FILE)
from isocrates.ml.data import ROOT

_client = {}   # le client est créé une seule fois


class BudgetError(Exception):
    """Levée quand le budget ne permet pas de continuer."""


def get_client():
    """Crée le client. Le SDK lit lui-même ANTHROPIC_API_KEY et relance les appels en cas d'erreur réseau."""
    if "client" not in _client:
        load_dotenv(ROOT / ".env")
        _client["client"] = anthropic.Anthropic()
    return _client["client"]


def compute_cost(input_tokens, output_tokens):
    """Coût d'un appel en dollars."""
    return (input_tokens * PRICE_INPUT + output_tokens * PRICE_OUTPUT) / 1_000_000


def read_spending():
    """Total dépensé depuis le début du projet."""
    if not SPENDING_FILE.exists():
        return {"total_dollars": 0.0, "appels": 0, "tokens_entree": 0, "tokens_sortie": 0}
    with open(SPENDING_FILE, encoding="utf-8") as f:
        return json.load(f)


def add_spending(input_tokens, output_tokens):
    """Ajoute un appel au total. Le fichier est mis à jour après chaque appel payé."""
    spending = read_spending()
    spending["total_dollars"] = round(spending["total_dollars"] + compute_cost(input_tokens, output_tokens), 6)
    spending["appels"] += 1
    spending["tokens_entree"] += input_tokens
    spending["tokens_sortie"] += output_tokens
    with open(SPENDING_FILE, "w", encoding="utf-8") as f:
        json.dump(spending, f, indent=2)


def announce_cost(n_calls, input_per_call, output_per_call, approved=False):
    """À appeler avant chaque lancement : affiche le total dépensé et l'estimation.
    Bloque si l'estimation dépasse BUDGET_ASK sans accord."""
    estimate = n_calls * compute_cost(input_per_call, output_per_call)
    total = read_spending()["total_dollars"]
    print("Dépensé :", round(total, 4), "$ sur", BUDGET_TOTAL, "$ · estimation :", round(estimate, 4), "$ pour", n_calls,
          "appels (0 $ pour ceux déjà en cache)")
    if estimate > BUDGET_ASK and not approved:
        raise BudgetError("Estimation au-dessus de " + str(BUDGET_ASK) + " $ : accord de Bedis nécessaire.")


def check_budget(prompt_length):
    """Refuse un appel qui pourrait faire atteindre BUDGET_STOP.
    Cas le pire : un token par caractère en entrée, et la sortie maximale."""
    worst_cost = compute_cost(prompt_length, MAX_TOKENS)
    if read_spending()["total_dollars"] + worst_cost >= BUDGET_STOP:
        raise BudgetError("Arrêt : le total dépensé approche " + str(BUDGET_STOP) + " $.")


def call_llm(system, user, field):
    """Un appel au LLM, qui répond par un JSON {field: texte}.

    Renvoie un dictionnaire : value, stop_reason, input_tokens, output_tokens, cost, seconds.
    Un appel identique déjà fait est relu dans le cache : il ne coûte rien."""
    schema = {
        "type": "object",
        "properties": {field: {"type": "string"}},
        "required": [field],
        "additionalProperties": False,
    }
    request = {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
    }

    # Le nom du fichier de cache est l'empreinte de la demande complète
    request_text = json.dumps(request, sort_keys=True, ensure_ascii=False)
    path = CACHE_DIR / (hashlib.sha256(request_text.encode("utf-8")).hexdigest() + ".json")
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    check_budget(len(request_text))
    start = time.perf_counter()
    message = get_client().messages.create(**request)
    seconds = time.perf_counter() - start
    add_spending(message.usage.input_tokens, message.usage.output_tokens)

    # Si le modèle refuse ou est coupé, il n'y a pas de réponse utilisable : value reste vide
    value = ""
    if message.stop_reason == "end_turn":
        for block in message.content:
            if block.type == "text":
                value = json.loads(block.text)[field]

    result = {
        "value": value,
        "stop_reason": message.stop_reason,
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "cost": compute_cost(message.usage.input_tokens, message.usage.output_tokens),
        "seconds": seconds,
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def refusal_text(message):
    """Raison donnée par l'API quand ses filtres de sécurité bloquent une demande (vide sinon)."""
    if message.stop_reason != "refusal" or message.stop_details is None:
        return ""
    return str(message.stop_details.category) + " : " + str(message.stop_details.explanation)


def call_llm_turn(system, messages, schema, tools=None, tools_allowed=True, one_tool=False,
                  show_summary=False):
    """Un tour de conversation, avec outils possibles (agent Enquêteur).

    Renvoie : content (blocs de la réponse), stop_reason, input_tokens, output_tokens, cost, seconds.
    one_tool=True : un seul outil par tour. show_summary=True : l'API joint un résumé de la réflexion du modèle.
    Même cache et même suivi du budget que call_llm."""
    request = {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": messages,
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
    }
    if show_summary:
        request["thinking"] = {"type": "adaptive", "display": "summarized"}
    if tools is not None:
        request["tools"] = tools
        if not tools_allowed:
            request["tool_choice"] = {"type": "none"}   # dernier tour : le LLM doit conclure
        elif one_tool:
            request["tool_choice"] = {"type": "auto", "disable_parallel_tool_use": True}

    request_text = json.dumps(request, sort_keys=True, ensure_ascii=False)
    path = CACHE_DIR / (hashlib.sha256(request_text.encode("utf-8")).hexdigest() + ".json")
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    check_budget(len(request_text))
    start = time.perf_counter()
    message = get_client().messages.create(**request)
    seconds = time.perf_counter() - start
    add_spending(message.usage.input_tokens, message.usage.output_tokens)

    content = []
    for block in message.content:
        # Tous les blocs sont gardés, réflexion comprise : l'API demande de les renvoyer tels quels
        content.append(block.model_dump(mode="json", exclude_none=True))
    result = {
        "content": content,
        "stop_reason": message.stop_reason,
        "refusal": refusal_text(message),
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "cost": compute_cost(message.usage.input_tokens, message.usage.output_tokens),
        "seconds": seconds,
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result
