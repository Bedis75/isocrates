# isocrates

**Intelligent SOC · Reasoning Agents for Triage, Explanation & Security**

Le ML détecte, les agents LLM expliquent, l'humain décide. Projet fédéré IA, M2 Data Science, ISI Mahdia.

Le détail de chaque étape est dans `JOURNAL.md`.

## Résultats principaux

Données : LYCOS-IDS2017, découpage temporel. L'évaluation complète est dans `notebooks/08_evaluation.ipynb`.

- **Détection.** Random Forest pour les attaques connues (macro-F1 0,957), autoencodeur pour les inconnues : il voit presque tout le portscan et le DDoS, mais presque aucun flux des attaques web.
- **Pourquoi pas XGBoost ?** Testé avec 5 graines (`notebooks/03b_xgboost_vs_rf.ipynb`) : macro-F1 de 0,954 contre 0,972 pour le Random Forest sur la validation, égalité sur le test connu. Le Random Forest est gardé.
- **Et un Transformer ?** Testé pour lire la suite des flux d'une machine (`notebooks/04d_transformer_sequences.ipynb`) : rappel moyen de 0,64 contre 0,87 pour l'autoencodeur sur la validation. Le même réseau sans l'histoire obtient 0,88 : l'histoire n'aide pas. L'autoencodeur est gardé.
- **Tri.** Sur jeudi et vendredi, 655 443 flux donnent 487 incidents. Le tri en fait lire 185 et garde les 13 attaques.
- **Agents.** Test final sur 50 incidents, aucune attaque perdue :

| Incidents à lire | Sans tri | Avec tri |
|---|---:|---:|
| ML seul | 50 | 33 |
| ML + LLM sans outils | 35 | 29 |
| ML + Enquêteur (LLM avec outils) | 32 | 27 |

- **Stabilité de l'Enquêteur** (validation, `notebooks/09_stabilite_enqueteur.ipynb`). Aucune des 7 attaques n'est écartée en 20 réponses, ni en 10 réponses quand l'étiquette du Random Forest est cachée. Mais 17 fausses alertes sur 60 sont lues ou non selon le hasard du LLM.
- **Coût.** Environ 0,004 $ par incident à lire, 0,001 $ par question à l'assistant, 1,37 $ pour tout le projet.
- **Assistant de l'analyste** (`notebooks/10_assistant_analyste.ipynb`). 28 réponses justes sur 28 selon le correcteur automatique (88 à 100 %), aucun ordre accepté. Mais une phrase fausse, trouvée à la relecture, est passée sans avertissement. Après correction (`notebooks/10b_assistant_corrige.ipynb`, 20 questions nouvelles), ce défaut n'apparaît plus, mais deux autres phrases fausses sont passées. **L'assistant n'est pas validé.**

![Incidents à lire selon la configuration](reports/08_configurations.png)

## Limites

- **Peu d'attaques :** 13 au test final. « 0 perdue » reste compatible avec un vrai taux allant jusqu'à 23 %.
- **Stabilité mesurée sur 7 attaques connues du Random Forest :** cacher leur étiquette imite une attaque inconnue, mais n'en est pas vraiment une.
- **Écarts non prouvés :** l'avantage de l'Enquêteur sur le LLM sans outils peut venir du hasard.
- **Beaucoup de fausses alertes :** 93 % des incidents gardés par le tri.
- **Un peu de futur dans 4 colonnes :** les comptages par minute incluent jusqu'à 60 s après le flux, pour tous les modèles.
- **Un seul réseau de test,** et aucun analyste n'a essayé l'interface.
- **Assistant peu mesuré :** 50 questions écrites par nous, avec des décisions fictives. Le contrôle repère un nombre ou un cas inventé, pas une phrase mal interprétée.
- **Pas de comparaison avec un LLM seul :** toutes les versions reçoivent les incidents préparés par le ML.

## Interface de l'analyste

Testée avec Python 3.11, dans l'environnement conda `isocrates` (versions dans `requirements.txt`). Toutes les commandes se lancent depuis la racine du projet.

```bash
conda activate isocrates
```

**1. Préparer les données** (une seule fois, environ une minute, 0 $) :

```bash
python src/isocrates/app/prepare_replay.py
```

Ce script écrit `data/app/rejeu.json`. Il a besoin des données, des modèles et du cache du LLM (`data/`, `models/`, `cache/`), qui ne sont pas dans Git. Si une réponse manque dans le cache, il s'arrête sans appeler l'API.

**2. Préparer les données de la carte et de l'assistant** (une seule fois, 0 $) :

```bash
python src/isocrates/app/prepare_assistant.py
```

**3. Lancer l'interface**, puis ouvrir http://localhost:8600 :

```bash
python src/isocrates/web/server.py
```

`Ctrl+C` pour l'arrêter. Elle marche sans clé API ni internet (sauf l'assistant), et n'est visible que depuis cet ordinateur.

**Plan B, l'ancien écran Streamlit**, sur http://localhost:8501 :

```bash
streamlit run src/isocrates/app/interface.py
```

- **Aucune action n'est exécutée.** L'interface note seulement les décisions, dans `data/app/decisions.jsonl`. Ce fichier n'est pas dans Git : à sauvegarder si les décisions comptent.
- **Une action qui change le système** (filtrage, double authentification...) ne peut être approuvée qu'après une vérification qui confirme l'attaque, et jamais si l'incident est conclu « fausse alerte ».
- Les incidents sont affichés avec un **numéro neutre** (`cas_01` à `cas_67`), dans l'ordre d'arrivée. Le journal garde l'identifiant d'origine.
- C'est un **rejeu** de 67 incidents choisis, pas une vraie journée de trafic.

### L'assistant

L'analyste pose une question (« pourquoi ce cas est-il urgent ? », « est-ce que j'ai déjà vu un cas pareil ? »). L'assistant cherche avec des outils en lecture seule et montre ses preuves. **Il ne décide rien et n'agit pas.**

Il a besoin d'internet et de la clé `ANTHROPIC_API_KEY` dans `.env`. Sans elle, un message s'affiche et le reste de l'écran marche. Les questions sont gardées dans `data/app/questions.jsonl`, sans adresse IP.

**Pour une démonstration,** avec des décisions fictives et sans toucher au vrai journal :

```bash
python src/isocrates/app/assistant_eval.py
ISOCRATES_JOURNAL=$PWD/data/app/decisions_fictives_demo.jsonl python src/isocrates/web/server.py
```

La première commande remet le journal fictif à zéro. La seconde marche aussi avec Streamlit.

![Schéma de l'assistant](reports/10_schema_assistant.png)

## Tests (sans LLM)

```bash
python -m unittest discover -s tests
```

Dans l'environnement `isocrates`, les 6 tests de XGBoost sont sautés. Pour les lancer :

```bash
~/envs/isocrates-gpu/bin/python -m unittest tests.test_boosting
```

## Second environnement (XGBoost et carte graphique)

Le notebook 03b a besoin de XGBoost, et le notebook 04d de la carte graphique. Ils s'exécutent avec `~/envs/isocrates-gpu`, dont les versions sont dans `requirements-gpu.txt`. Tout le reste du projet utilise `isocrates`.

```bash
cd notebooks
PATH=~/envs/isocrates-gpu/bin:$PATH jupyter nbconvert --to notebook --execute --inplace 03b_xgboost_vs_rf.ipynb
PATH=~/envs/isocrates-gpu/bin:$PATH jupyter nbconvert --to notebook --execute --inplace 04d_transformer_sequences.ipynb
```
