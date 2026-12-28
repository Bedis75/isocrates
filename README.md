# isocrates

**Intelligent SOC · Reasoning Agents for Triage, Explanation & Security**

Le ML détecte, les agents LLM expliquent, l'humain décide. Projet fédéré IA, M2 Data Science, ISI Mahdia.

Le détail de chaque étape est dans `JOURNAL.md`.

## Interface de l'analyste

Testée avec Python 3.11 et **Streamlit 1.69.0**, dans l'environnement conda `isocrates`. Toutes les commandes se lancent depuis la racine du projet.

```bash
conda activate isocrates
```

**1. Préparer les données** (une seule fois, environ une minute, 0 $) :

```bash
python src/isocrates/app/prepare_replay.py
```

Ce script écrit `data/app/rejeu.json`. Il a besoin des données, des modèles et du cache du LLM (`data/`, `models/`, `cache/`), qui ne sont pas dans Git. Si une réponse manque dans le cache, il s'arrête sans appeler l'API.

**2. Lancer l'interface**, puis ouvrir http://localhost:8501 :

```bash
streamlit run src/isocrates/app/interface.py
```

`Ctrl+C` pour l'arrêter. Elle marche sans clé API ni internet, et n'est visible que depuis cet ordinateur.

- **Aucune action n'est exécutée.** L'interface note seulement les décisions, dans `data/app/decisions.jsonl`. Ce fichier n'est pas dans Git : à sauvegarder si les décisions comptent.
- **Une action qui change le système** (filtrage, double authentification...) ne peut être approuvée qu'après une vérification qui confirme l'attaque, et jamais si l'incident est conclu « fausse alerte ».
- Les incidents sont affichés avec un **numéro neutre** (`cas_01` à `cas_67`), dans l'ordre d'arrivée. Le journal garde l'identifiant d'origine.
- C'est un **rejeu** de 67 incidents choisis, pas une vraie journée de trafic.

## Tests (sans LLM)

```bash
python -m unittest discover -s tests
```
