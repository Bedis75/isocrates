"""Recherche par mots-clés (BM25), avec filtre par type de fiche.

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/retrieval/bm25_index.py.
Différences : filtre par type, et un passage sans aucun mot commun avec la question est ignoré.
L'index n'est pas enregistré : le reconstruire prend moins d'une seconde.
"""
import re

import numpy as np
from rank_bm25 import BM25Okapi


def tokenize(text):
    """Met le texte en minuscules et le coupe en mots."""
    return re.findall(r"\w+", text.lower())


def build_bm25(chunks):
    """Construit l'index BM25. La ligne i de l'index correspond à chunks[i]."""
    tokenized = []
    for chunk in chunks:
        tokenized.append(tokenize(chunk["text"]))
    return BM25Okapi(tokenized)


def search_bm25(bm25, chunks, question, type, k):
    """Les k meilleurs passages du type demandé (type=None : tous les types)."""
    scores = bm25.get_scores(tokenize(question))
    order = np.argsort(-scores, kind="stable")   # du plus grand score au plus petit

    hits = []
    for row in order:
        if len(hits) == k or scores[row] <= 0:
            break
        # Le filtre passe AVANT la coupure à k : sinon un type rare pourrait disparaître
        if type is not None and chunks[row]["type"] != type:
            continue
        hit = dict(chunks[row])
        hit["score"] = float(scores[row])
        hits.append(hit)
    return hits
