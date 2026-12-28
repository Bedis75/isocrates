"""Découpage des fiches en fenêtres de mots qui se chevauchent.

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/ingestion/chunk.py.
Différence : le nom de la fiche est ajouté au début de chaque fenêtre, pour qu'un passage
du milieu d'une longue fiche garde son sujet.
"""
from isocrates.rag.config import CHUNK_WORDS, OVERLAP_WORDS


def split_into_windows(text, size=CHUNK_WORDS, overlap=OVERLAP_WORDS):
    """Coupe un texte en fenêtres de `size` mots ; deux fenêtres voisines partagent `overlap` mots."""
    words = text.split()
    step = size - overlap
    windows = []
    start = 0
    while True:
        window_words = words[start:start + size]
        windows.append(" ".join(window_words))
        if start + size >= len(words):   # la fenêtre atteint la fin du texte
            break
        start += step
    return windows


def chunk_fiches(fiches):
    """Découpe toutes les fiches. Les fenêtres d'une même fiche ont le même doc_id."""
    chunks = []
    for fiche in fiches:
        for position, window in enumerate(split_into_windows(fiche["text"])):
            chunks.append({
                "chunk_id": fiche["doc_id"] + "#" + str(position),
                "doc_id": fiche["doc_id"],
                "type": fiche["type"],
                "name": fiche["name"],
                "tactic": fiche["tactic"],
                "text": fiche["name"] + ". " + window,
            })
    return chunks
