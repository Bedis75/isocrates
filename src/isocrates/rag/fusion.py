"""Fusion de plusieurs classements par leurs rangs (Reciprocal Rank Fusion, RRF).

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/retrieval/fusion.py.
"""
from isocrates.rag.config import RRF_K


def get_score(passage):
    """Clé de tri : le score du passage."""
    return passage["score"]


def fuse_rankings(rankings):
    """Chaque passage reçoit la somme de 1 / (RRF_K + rang) sur les classements où il apparaît.

    On compare des rangs et non des scores, car un score BM25 et une similarité n'ont pas la même échelle."""
    fused = {}
    for ranking in rankings:
        for rank, passage in enumerate(ranking, start=1):
            chunk_id = passage["chunk_id"]
            if chunk_id not in fused:
                fused[chunk_id] = dict(passage)
                fused[chunk_id]["score"] = 0.0
            fused[chunk_id]["score"] += 1 / (RRF_K + rank)
    return sorted(fused.values(), key=get_score, reverse=True)
