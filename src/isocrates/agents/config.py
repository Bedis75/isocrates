"""Réglages du LLM : modèle, prix, budget, dossiers."""
from isocrates.ml.data import ROOT

MODEL = "claude-haiku-5-5"   # aucun autre modèle sans l'accord de Bedis
EFFORT = "medium"            # quantité de réflexion du modèle, la même pour toutes les méthodes
MAX_TOKENS = 8000            # réflexion comprise ; une réponse utile en demande beaucoup moins

# Prix en dollars par million de tokens (prompts de moins de 100 000 tokens), relevés le 28 décembre 2026
PRICE_INPUT = 0.10
PRICE_OUTPUT = 0.50

# Budget du projet, en dollars
BUDGET_TOTAL = 10.0
BUDGET_STOP = 8.0            # on arrête tout avant de dépasser ce total
BUDGET_ASK = 0.50            # au-dessus de cette estimation, il faut l'accord de Bedis

SPENDING_FILE = ROOT / "eval" / "depenses_llm.json"
CACHE_DIR = ROOT / "cache" / "llm"   # ignoré par Git
