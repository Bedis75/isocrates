"""Rerank : un modèle relit chaque couple (question, passage) et lui donne une note.

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/retrieval/reranker.py.
Différence : on ne coupe pas la liste ici, car il faut d'abord regrouper les passages par fiche.
"""
from sentence_transformers import CrossEncoder

from isocrates.rag.config import RERANKER_MODEL, RERANKER_REVISION
from isocrates.rag.fusion import get_score


def load_reranker():
    """Charge le modèle de rerank (sur CPU)."""
    return CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, device="cpu")


def rerank(model, question, passages):
    """Reclasse les passages du plus pertinent au moins pertinent."""
    if len(passages) == 0:
        return []
    pairs = []
    for passage in passages:
        pairs.append((question, passage["text"]))
    scores = model.predict(pairs, show_progress_bar=False)

    reranked = []
    for passage, score in zip(passages, scores):
        new_passage = dict(passage)
        new_passage["score"] = float(score)
        reranked.append(new_passage)
    return sorted(reranked, key=get_score, reverse=True)
