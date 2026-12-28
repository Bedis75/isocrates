"""Mesures de la recherche, au niveau des fiches (doc_id).

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/eval/retrieval_metrics.py.
"""


def hit_at_k(found_ids, expected_ids, k):
    """1 si au moins une bonne fiche est dans les k premières, sinon 0."""
    for doc_id in found_ids[:k]:
        if doc_id in expected_ids:
            return 1
    return 0


def reciprocal_rank(found_ids, expected_ids):
    """1 / rang de la première bonne fiche (1 si elle est première, 0,5 si deuxième...), 0 si absente.
    La moyenne sur les questions est le MRR."""
    for rank, doc_id in enumerate(found_ids, start=1):
        if doc_id in expected_ids:
            return 1 / rank
    return 0.0
