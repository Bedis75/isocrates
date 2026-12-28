"""Réglages du RAG (recherche dans ATT&CK et D3FEND).

Les valeurs viennent du système B2 (recherche hybride + rerank) de mon projet précédent :
https://github.com/Bedis75/multi-agent-rag (commit c6df79a, fichiers src/config.py et config.yaml).
Elles sont reprises telles quelles : rien n'est réglé sur les questions d'évaluation d'ISOCRATES.
"""
from isocrates.ml.data import ROOT

# Fichiers officiels (téléchargés le 28 décembre 2026)
ATTACK_FILE = ROOT / "data" / "raw" / "attack" / "enterprise-attack-20.2.json"
D3FEND_FILE = ROOT / "data" / "raw" / "d3fend" / "d3fend-1.6.0.csv"
D3FEND_LINKS_SOURCE = ROOT / "data" / "raw" / "d3fend" / "d3fend-full-mappings-1.6.0.csv"

# Fichiers produits par le notebook 06 (non versionnés)
RAG_DIR = ROOT / "data" / "rag"
FICHES_FILE = RAG_DIR / "fiches.json"
CHUNKS_FILE = RAG_DIR / "chunks.json"
D3FEND_LINKS_FILE = RAG_DIR / "liens_d3fend.json"
CHROMA_DIR = RAG_DIR / "chroma_db"
COLLECTION = "connaissances"

# Types de fiches
TECHNIQUE = "technique"
MITIGATION = "mitigation"
D3FEND = "d3fend"
TYPES = [TECHNIQUE, MITIGATION, D3FEND]

# Fenêtres de mots
CHUNK_WORDS = 150
OVERLAP_WORDS = 30

# Modèles. La révision est fixée pour obtenir toujours les mêmes résultats.
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANKER_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
BATCH_SIZE = 64

# Recherche
CANDIDATES = 30   # nombre de passages gardés par BM25 et par les vecteurs
RRF_K = 60        # constante de la fusion des rangs
