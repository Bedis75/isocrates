"""Recherche par le sens (vecteurs) dans ChromaDB, avec filtre par type de fiche.

Adapté de https://github.com/Bedis75/multi-agent-rag (commit c6df79a),
src/retrieval/dense_index.py et src/retrieval/embedder.py. Différence : filtre par type.
"""
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from isocrates.rag.config import BATCH_SIZE, CHROMA_DIR, COLLECTION, EMBEDDING_MODEL, EMBEDDING_REVISION

METADATA_FIELDS = ["doc_id", "type", "name", "tactic"]


def load_embedding_model():
    """Charge le modèle qui transforme un texte en vecteur (sur CPU)."""
    return SentenceTransformer(EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device="cpu")


def embed(model, texts):
    """Vecteurs de longueur 1 : la similarité cosinus devient un simple produit."""
    vectors = model.encode(texts, batch_size=BATCH_SIZE, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()


def open_client():
    """Ouvre la base ChromaDB sur le disque, sans envoi de statistiques d'usage."""
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))


def build_collection(model, chunks):
    """Recrée la collection avec tous les passages et leurs vecteurs."""
    client = open_client()
    for collection in client.list_collections():
        if collection.name == COLLECTION:
            client.delete_collection(COLLECTION)
    # embedding_function=None : on donne nos vecteurs, ChromaDB ne télécharge aucun modèle
    collection = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"}, embedding_function=None)

    ids = []
    texts = []
    metadatas = []
    for chunk in chunks:
        metadata = {}
        for field in METADATA_FIELDS:
            metadata[field] = chunk[field]
        ids.append(chunk["chunk_id"])
        texts.append(chunk["text"])
        metadatas.append(metadata)
    collection.add(ids=ids, embeddings=embed(model, texts), documents=texts, metadatas=metadatas)
    return collection


def open_collection():
    """Ouvre la collection déjà construite."""
    return open_client().get_collection(COLLECTION, embedding_function=None)


def search_dense(collection, model, question, type, k):
    """Les k passages les plus proches de la question, du type demandé (type=None : tous les types)."""
    type_filter = None
    if type is not None:
        type_filter = {"type": type}
    result = collection.query(query_embeddings=embed(model, [question]), n_results=k, where=type_filter)

    hits = []
    for i, chunk_id in enumerate(result["ids"][0]):
        hit = dict(result["metadatas"][0][i])
        hit["chunk_id"] = chunk_id
        hit["text"] = result["documents"][0][i]
        hit["score"] = 1 - result["distances"][0][i]   # distance cosinus -> similarité
        hits.append(hit)
    return hits
