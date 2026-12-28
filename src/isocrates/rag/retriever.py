"""Les deux fonctions que les agents utiliseront : get_by_id et search.

La recherche hybride (BM25 + vecteurs, fusion RRF, rerank) est adaptée du système B2 de
https://github.com/Bedis75/multi-agent-rag (commit c6df79a), src/retrieval/retriever.py.
Différences : filtre par type, regroupement par fiche, recherche directe par identifiant.
"""
import json

from isocrates.rag.bm25_index import build_bm25, search_bm25
from isocrates.rag.config import CANDIDATES, CHUNKS_FILE, D3FEND_LINKS_FILE, FICHES_FILE, TYPES
from isocrates.rag.dense_index import load_embedding_model, open_collection, search_dense
from isocrates.rag.fusion import fuse_rankings
from isocrates.rag.reranker import load_reranker, rerank

METHODS = ["bm25", "vecteurs", "hybride"]

# Chargés une seule fois, au premier appel (les modèles prennent quelques secondes)
_fiches = {}
_resources = {}


def load_fiches():
    """Toutes les fiches, rangées par doc_id."""
    if len(_fiches) == 0:
        with open(FICHES_FILE, encoding="utf-8") as f:
            for fiche in json.load(f):
                _fiches[fiche["doc_id"]] = fiche
        # Défenses D3FEND liées à chaque technique (fichier produit par le notebook 07)
        if D3FEND_LINKS_FILE.exists():
            with open(D3FEND_LINKS_FILE, encoding="utf-8") as f:
                for technique_id, defenses in json.load(f).items():
                    _fiches[technique_id]["d3fend"] = defenses
    return _fiches


def load_resources():
    """Les passages, les deux index et les deux modèles."""
    if len(_resources) == 0:
        with open(CHUNKS_FILE, encoding="utf-8") as f:
            chunks = json.load(f)
        _resources["chunks"] = chunks
        _resources["bm25"] = build_bm25(chunks)
        _resources["collection"] = open_collection()
        _resources["embedding_model"] = load_embedding_model()
        _resources["reranker"] = load_reranker()
    return _resources


def get_by_id(doc_id):
    """La fiche complète d'un identifiant connu, par exemple "T1046" (None s'il n'existe pas).

    Une technique contient ses mitigations officielles : elles viennent des relations de MITRE,
    pas d'une recherche, donc il n'y a aucun risque d'erreur de classement.
    « d3fend » contient les défenses liées par D3FEND, déduites d'objets communs : c'est moins précis."""
    return load_fiches().get(doc_id)


def group_by_fiche(passages):
    """Garde le meilleur passage de chaque fiche. Les passages sont déjà triés du meilleur au moins bon."""
    seen = set()
    best = []
    for passage in passages:
        if passage["doc_id"] not in seen:
            seen.add(passage["doc_id"])
            best.append(passage)
    return best


def search(question, type=None, k=5, method="hybride"):
    """Les k fiches les plus utiles pour une question en anglais.

    type : "technique", "mitigation", "d3fend", ou None pour tout chercher.
    method : "hybride" (par défaut) ; "bm25" et "vecteurs" servent à la comparaison."""
    if type is not None and type not in TYPES:
        raise ValueError("type inconnu : " + str(type))
    if method not in METHODS:
        raise ValueError("méthode inconnue : " + str(method))
    resources = load_resources()

    # On ne lance que les recherches utiles à la méthode choisie
    if method in ["bm25", "hybride"]:
        bm25_hits = search_bm25(resources["bm25"], resources["chunks"], question, type, CANDIDATES)
    if method in ["vecteurs", "hybride"]:
        dense_hits = search_dense(resources["collection"], resources["embedding_model"], question, type, CANDIDATES)

    if method == "bm25":
        passages = bm25_hits
    elif method == "vecteurs":
        passages = dense_hits
    else:
        candidates = fuse_rankings([dense_hits, bm25_hits])
        passages = rerank(resources["reranker"], question, candidates)

    # Regrouper d'abord, couper ensuite : sinon une longue fiche prendrait plusieurs places
    return group_by_fiche(passages)[:k]


def search_without_rerank(question, type=None, k=20):
    """Fusion BM25 + vecteurs, sans rerank (méthode C du notebook 07).
    Le notebook 06 a montré que le rerank perd de bonnes fiches : ici, c'est le LLM qui choisit."""
    resources = load_resources()
    bm25_hits = search_bm25(resources["bm25"], resources["chunks"], question, type, CANDIDATES)
    dense_hits = search_dense(resources["collection"], resources["embedding_model"], question, type, CANDIDATES)
    return group_by_fiche(fuse_rankings([dense_hits, bm25_hits]))[:k]


def add_rf_hint(question, rf_label):
    """Ajoute l'étiquette du RF à la question, comme un simple indice.

    Elle n'est jamais un filtre : le RF ne connaît que 7 attaques et appelle « dos_hulk » 97,7 % des
    flux de DDoS. « inconnu » et « benign » ne nomment aucune attaque, donc on n'ajoute rien."""
    if rf_label is None or rf_label in ["inconnu", "benign"]:
        return question
    return question + " Unverified hint: " + rf_label.replace("_", " ") + "."
