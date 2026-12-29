# ISOCRATES · Contexte du projet pour Claude Code

**Intelligent SOC · Reasoning Agents for Triage, Explanation & Security**

Projet fédéré IA de Bedis : projet de classe du module « Projet fédéré IA », M2 Data Science, ISI Mahdia (Tunisie).
Suivi par la professeure du module. Rendu final : **fin novembre 2026** (code + rapport + présentation).
Dépôt : https://github.com/Bedis75/isocrates

Langue : **français** pour les notebooks, les commentaires, les messages de commit et les explications.

---

## 1. L'idée en une phrase

Le ML détecte, les agents LLM expliquent, l'humain décide.

Un SOC reçoit trop d'alertes (Alahmadi et al., USENIX Security 2022). Le ML seul affiche des scores trop optimistes à cause du mélange aléatoire des données (Arp et al., USENIX Security 2022), et le LLM seul détecte mal (Houssel et al., 2024). ISOCRATES combine les trois.

## 2. Architecture

```
Flux réseau (LYCOS-IDS2017)
  │
  ▼
1 · MACHINE LEARNING (filtrer)
  ├─ Prétraitement : caractéristiques par flux + par IP source et par minute
  ├─ Supervisé (attaques CONNUES + label, ex. ftp_patator)
  │     Random Forest multi-classe   ⟷ comparé à un MLP
  ├─ Non supervisé (attaques INCONNUES)
  │     Autoencodeur (PyTorch, erreur de reconstruction)   ⟷ comparé à l'Isolation Forest
  │     Les deux sont entraînés et évalués ; le meilleur sur val est gardé dans le pipeline final (tests : mesure seulement, règle 7)
  ├─ Fusion : supervisé « attaque » → label ; détecteur d'anomalies seul → label « inconnu »
  ├─ SHAP (TreeExplainer) → pourquoi cette alerte
  └─ Regroupement : flux suspects (même IP source + fenêtre de temps) → incident JSON
  │
  ▼
2 · AGENTS LLM (LangGraph · comprendre)
  ├─ Agent Enquêteur (ReAct + outils Python sur les données réseau)
  ├─ Agent ATT&CK (RAG sur MITRE ATT&CK ; part du label pour réduire la recherche)
  ├─ Agent Rapport (sortie Pydantic, format imposé)
  └─ Agent Réponse (RAG sur les mitigations MITRE + D3FEND) → actions PROPOSÉES
  │
  ▼
3 · HUMAIN (décider)
  └─ Interface web (étape 29 ; Streamlit reste le plan B) : l'analyste valide ou rejette chaque action ; tout est journalisé.
     AUCUNE action n'est exécutée automatiquement.
     Un assistant répond à ses questions (outils en lecture seule, étapes 27 et 28).
```

### Comparaisons prévues (demandées par la professeure)
- Random Forest **vs** MLP (attaques connues) ; et **vs** XGBoost (étape 25, demandé par Bedis)
- Autoencodeur **vs** Isolation Forest (attaques inconnues) ; et **vs** Transformer sur les séquences de flux (étape 26, demandé par Bedis)
- Agents **avec vs sans** le label transmis par le RF

## 3. Données : LYCOS-IDS2017 (état actuel)

Version corrigée de CICIDS2017 (Rosay et al., ICISSP 2022). Étiquetage déjà fait avec le script des auteurs `labelling.py`.

Fichiers étiquetés : `data/raw/lycos_labelled/` (5 CSV, 844 Mo, un par jour)

| Jour | Normal | Attaques | Rôle |
|---|---|---|---|
| Lundi (lun) | 367 181 | aucune | entraînement + validation |
| Mardi (mar) | 312 675 | ftp_patator 4 003 · ssh_patator 2 959 | entraînement + validation |
| Mercredi (mer) | 318 933 | dos_hulk 158 988 · dos_goldeneye 6 765 · dos_slowloris 5 674 · dos_slowhttptest 4 866 · heartbleed 11 | entraînement + validation |
| Jeudi (jeu) | 110 448 | webattack_bruteforce 1 360 · webattack_xss 661 · webattack_sql_injection 12 | **test** |
| Vendredi (ven) | 286 438 | portscan 160 106 · ddos 95 683 · bot 735 | **test** |

- 83 colonnes, 0 valeur manquante, 0 infinie, 0 doublon (timestamp lu en float64 ; les 11 doublons vus par `explore.py` venaient du cast float32).
- `flag_urg`, `fwd_flag_urg`, `bwd_flag_urg` sont constantes (toujours 0) : à retirer.
- 12 classes d'attaque sur 13 viennent de `172.16.0.1` (seul bot vient de 5 postes `192.168.10.x`) : la fuite par IP est confirmée.
- 100 % des attaques de train ont le profil « 1 machine et 1 port par minute » (`w_dst_hosts` = `w_dst_ports` = 1), contre 8,8 % du benign de train. La détection web du MLP en dépend (notebook 04b).
- Pas d'infiltration (retirée par les auteurs).
- Colonne cible : `label` (valeurs en minuscules, `benign` = normal).
- Colonnes identifiants (JAMAIS utilisées comme caractéristiques du modèle) :
  `flow_id`, `src_addr`, `src_port`, `dst_addr`, `timestamp`, `label`.
- `dst_port` et `ip_prot` peuvent servir de caractéristiques.
- Les 75 autres colonnes sont des caractéristiques de flux (LycoSTand) : `flow_duration`, `pkt_len_*`, `fwd_*`, `bwd_*`, `iat_*`, `flag_SYN`, `flag_rst`, etc.

Autres fichiers dans `data/raw/lycos/lycos-ids2017/` : flux bruts LycoSTand, CSV originaux de CICIDS2017, scripts des auteurs. Ne pas les modifier.

## 4. Règles méthodologiques (NON négociables)

1. **Découpage temporel uniquement**, jamais aléatoire.
   - lun, mar, mer, **temporel par classe, 70/15/15** (décidé le 4 nov. 2026) : pour chaque attaque, ses 70 % de flux les plus anciens en train, les 15 % suivants en val (réglages, seuils), les 15 % les plus récents en test_connu ; benign coupé 70/15/15 dans chaque jour. Dans chaque groupe, val vient après train et test_connu après val.
   - test_inconnu = jeu + ven en entier (attaques jamais vues par le modèle supervisé).
   Raisons : par classe, car un 80/20 par jour ne laissait que 11 heartbleed en val (notebook 01) ; test_connu, car la val sert à choisir les réglages (scores un peu optimistes) et LYCOS ne rejoue aucune attaque un autre jour. Heartbleed (11 flux, 2 en test_connu) est exclu du macro-F1 de test_connu. Limite : test_connu vient du même jour que le train, juste après lui, donc c'est plus facile qu'une attaque rejouée un autre jour. À justifier dans le rapport.
   Justification : Arp et al. 2022 (piège P3 data snooping), Ndichu et al. 2026 (Table 4).
2. **Ne PAS utiliser `create_datasets.py`** des auteurs : il mélange au hasard.
3. **Ne jamais caster `timestamp` en float32** : précision perdue (environ 2 minutes). Le lire en `float64` (`dtype={"timestamp": "float64"}`) et vérifier son unité (secondes, ms ou µs) avant les fenêtres de temps.
4. **IP et ports source exclus des caractéristiques** (les attaquants ont toujours les mêmes IP : fuite d'information). Ils servent seulement au regroupement et aux caractéristiques de fenêtre.
5. **Métriques par classe**, pas seulement globales (fort déséquilibre). Priorité au **rappel** sur les attaques de test_connu et test_inconnu.
6. Le Random Forest ne connaît aucune attaque de jeu/ven : c'est voulu. L'autoencodeur doit les attraper.
7. Ajustements (scaler, seuils, réglages) **ajustés sur train/val uniquement**, jamais sur test_connu ni test_inconnu. test_connu se mesure une seule fois, réglages figés.
8. Aucun résultat inventé : seuls les chiffres réellement obtenus vont dans le rapport.

## 5. Caractéristiques de fenêtre à ajouter

Par IP source et par minute (fenêtre de 60 s) :
- `w_conn` : nombre de connexions
- `w_dst_ports` : nombre de ports de destination distincts
- `w_dst_hosts` : nombre de machines distinctes contactées
- `w_rst_rate` : proportion de flux avec RST

Elles rendent un scan visible même sur un seul flux.

## 6. Traçabilité (souhait de Bedis)

- **Une étape = un notebook numéroté** dans `notebooks/`, avec :
  1. une cellule Markdown en tête (titre, date, ce qui est fait et pourquoi) ;
  2. du code court et commenté ;
  3. des sorties visibles (tableaux, graphiques) ;
  4. une cellule « Observations » à la fin.
- Le code réutilisable va dans `src/isocrates/` (les notebooks l'importent).
- **Style « code d'étudiant »** : Bedis doit pouvoir expliquer chaque ligne à la professeure. Boucles `for` simples, variables intermédiaires nommées, petites fonctions avec docstring, commentaires en français sur le *pourquoi*. Éviter lambdas, `.pipe`, `np.select`, longues chaînes de méthodes, compréhensions imbriquées, pipelines sklearn quand deux lignes manuelles suffisent.
- Les figures sont enregistrées dans `reports/` (PNG, 150 dpi).
- Un commit Git par étape terminée, message en français. **Seul Bedis committe et pousse** : Claude donne les commandes.
- **`JOURNAL.md` à la racine : à compléter après CHAQUE action** (nouvelle entrée datée « Étape N » : ce qui a été fait, pourquoi, fichiers créés/modifiés, chiffres réellement obtenus, décisions ouvertes). Bedis l'envoie à une autre IA pour qu'elle lui explique le travail : écrire clairement, sans jargon non expliqué. Mettre aussi à jour « Questions ouvertes » et « Prochaine étape ».

Notebooks prévus :
- `01_donnees_lycos.ipynb` : exploration, qualité, classes par jour
- `02_preparation.ipynb` : nettoyage, fenêtres, découpage temporel → `data/processed/{train,val,test_connu,test_inconnu}.parquet` + `features.json`
- `03_supervise_rf_mlp.ipynb` : RF multi-classe vs MLP, mesure finale sur test_connu, détection sur test_inconnu, SHAP
- `03b_xgboost_vs_rf.ipynb` : XGBoost vs RF gardé, 5 graines, décision sur val (s'exécute avec `~/envs/isocrates-gpu`)
- `04_anomalies_ae_if.ipynb` : autoencodeur vs Isolation Forest, seuil au 99e percentile de val
- `04b_verification_mlp.ipynb` : le MLP triche-t-il ? Colonnes décisives, retrait de colonnes, stabilité sur 5 graines
- `04c_fenetres_rf_ae.ipynb` : dépendance du RF et de l'autoencodeur aux fenêtres, 5 graines
- `04d_transformer_sequences.ipynb` : Transformer qui lit la suite des flux d'une machine, contre l'autoencodeur, 5 graines, décision sur val (s'exécute avec `~/envs/isocrates-gpu`, carte graphique)
- `05_fusion_incidents.ipynb` : fusion des scores, regroupement en incidents JSON
- `05b_priorisation_incidents.ipynb` : ordre de lecture des incidents et budget, choisis sur val
- `06_rag_attack.ipynb` : bases ATT&CK, mitigations, D3FEND dans ChromaDB + BM25
- `07_agents.ipynb` : graphe LangGraph des 4 agents
- `07b_enqueteur.ipynb` : agent Enquêteur (LangGraph), réglé sur val
- `07c_enqueteur_v4.ipynb` : dernière version de l'Enquêteur, mesure sur val
- `07d_test_final_enqueteur.ipynb` : test final de l'Enquêteur sur 50 incidents de test_inconnu (mesure faite, à ne pas refaire)
- `07e_graphe_complet.ipynb` : les 4 agents reliés, mesure sur val
- `07f_reponse_v2.ipynb` : agent Réponse v2 (trois règles dans le code), avant / après sur val
- (étape 22 : interface Streamlit, sans notebook ; tests avec `python -m unittest discover -s tests`)
- `08_evaluation.ipynb` : évaluation finale : ML seul, ML + LLM sans outils, ML + Enquêteur v4, avec et sans le tri, et les comparaisons demandées. **Pas de vrai « LLM seul »** : la version a) reçoit déjà les incidents du ML
- `09_stabilite_enqueteur.ipynb` : l'Enquêteur v4 donne-t-il toujours la même réponse ? (val, 5 à 20 réponses par incident ; puis les 7 attaques avec l'étiquette du RF cachée, 10 réponses)
- `10_assistant_analyste.ipynb` : l'assistant de l'écran Streamlit et sa mémoire des décisions, 10 questions de mise au point puis 30 mesurées une fois
- `10b_assistant_corrige.ipynb` : l'assistant corrigé (genre des éléments, listes complètes), 20 questions nouvelles mesurées une fois
- (étape 29 : interface web, sans notebook ; tests dans `tests/test_web.py`)

## 7. Environnement

- Windows + **WSL2 Ubuntu-24.04**, projet dans `~/dev/isocrates`
- Conda, environnement **`isocrates`**, Python 3.11 (environnement principal)
- Second environnement **`~/envs/isocrates-gpu`** (versions dans `requirements-gpu.txt`) : xgboost-cpu 3.2.0, shap 0.51.0, torch 2.14.1 avec carte graphique, sans seaborn. Sert aux notebooks 03b et 04d et à `tests/test_boosting.py`. Ne pas installer xgboost dans l'environnement conda
- Installé : pandas, pyarrow, numpy, scikit-learn, shap, matplotlib, seaborn, jupyter, tqdm, python-dotenv, torch 2.15 (version CPU), chromadb, rank-bm25, sentence-transformers, anthropic, langgraph, streamlit 1.69.0, fastapi 0.170.1 (versions dans `requirements.txt`)
- RAM : 9,7 Go (+ 8 Go de swap) → charger un jour à la fois si besoin, `float32` pour les caractéristiques (jamais pour `timestamp`)
- Connexion 4G limitée : prévenir avant tout gros téléchargement
- `.gitignore` exclut `data/`, `*.csv`, `*.parquet`, modèles, `.env`

## 8. Planning

| Semaine | Dates | Objectif |
|---|---|---|
| S1 | 21 → 27 oct. | Données : exploration, préparation, découpage (FAIT le 2 nov.) |
| S2 | 28 oct. → 3 nov. | ML : RF/MLP, autoencodeur/IF, SHAP, incidents |
| S3 | 4 → 10 nov. | RAG : ATT&CK, mitigations, D3FEND |
| S4 | 11 → 17 nov. | Agents LangGraph de bout en bout |
| S5 | 18 → 24 nov. | Streamlit + évaluation |
| S6 | 25 → 30 nov. | Rapport + présentation |

## 9. État actuel (29 décembre 2026)

Fait :
- [x] Dépôt cloné, structure créée (`notebooks/`, `src/isocrates/{ml,rag,agents,app}`, `eval/`, `reports/`, `data/`)
- [x] Environnement conda `isocrates`
- [x] LYCOS-IDS2017 téléchargé et étiqueté (`data/raw/lycos_labelled/`)
- [x] `src/isocrates/ml/explore.py` : exploration rapide (attention, il caste `timestamp` en float32 : ses Parquet sont à supprimer)

- [x] `data/processed/` vide (plus de Parquet faussés par `explore.py`)
- [x] Unité de `timestamp` vérifiée : **microsecondes** Unix, en UTC (heure locale du banc d'essai = UTC−3). Ce sont des entiers exacts en float64, triés dans chaque CSV. `flow_duration` est aussi en µs (max 120 s, le timeout de flux). Jeudi ne couvre que 3 h (11:59 → 14:59 UTC) : l'après-midi de l'infiltration a été retiré.

- [x] `src/isocrates/ml/data.py` (`load_day` : bons types) + notebook `01_donnees_lycos.ipynb` exécuté ; figures `reports/01_*.png`

- [x] Commit « Étape 01 » (4be80ff)
- [x] `src/isocrates/ml/prepare.py` + notebook `02_preparation.ipynb` : fenêtres 60 s, découpage par classe, `data/processed/{train,val,test}.parquet` + `features.json` (78 caractéristiques)

- [x] Commit « Étape 02 » (4afef56)
- [x] Code simplifié en style étudiant (modules + notebooks 01-02 ; données identiques, vérifié par hash)
- [x] `src/isocrates/ml/supervised.py` + notebook `03_supervise_rf_mlp.ipynb` : RF retenu (profondeur 10, macro-F1 val 0,968) vs MLP 128-64 (0,964) ; modèles dans `models/`

À faire maintenant :
- [x] Commit « Étape 03 » (6e248de)
- [x] Découpage 70/15/15 avec test_connu : `prepare.py`, notebooks 02 et 03 relancés. RF retenu : profondeur 20 (macro-F1 val 0,9757 ; test_connu sans heartbleed 0,9574). MLP 128-64 époque 9 (0,9775 ; 0,9334)
- [x] Commit « Étape 03 bis » (ddfc5d3) : code seulement, fait pendant que le notebook 03 tournait
- [x] Commit des résultats du test connu (7b63919)
- [x] PyTorch CPU installé ; `src/isocrates/ml/anomaly.py` + notebook `04_anomalies_ae_if.ipynb` : autoencodeur retenu (goulot 8, rappel moyen val 0,874) vs Isolation Forest (0,255). Sur test_inconnu : portscan et DDoS 100 %, bot 73,5 %, attaques web moins de 6 %, fausses alertes 1,53 %
- [x] Commit « Étape 04 » (41577af)
- [x] `src/isocrates/ml/verification.py` + notebook `04b_verification_mlp.ipynb` : la détection web du MLP dépend des fenêtres (0,1 à 2,3 % sans elles), pas de la pile TCP ni du rythme ; instabilité surtout due à l'arrêt à l'époque 1 (heartbleed) ; bot de l'autoencodeur 48 % ± 34 sur 5 graines
- [x] Commit « Étape 04 bis » (2bc8bc5)
- [x] Notebook `04c_fenetres_rf_ae.ipynb` : l'autoencodeur reste à 99 % sur portscan et 91 % sur DDoS sans fenêtres ; le RF chute sur DDoS (97 % à 17 %) ; bot instable dans tous les cas
- [x] Pipeline validé : RF + autoencodeur. `src/isocrates/ml/fusion.py` + notebook `05_fusion_incidents.ipynb` : `data/processed/incidents/` (incidents sans vraie étiquette, vérité à part). test_inconnu : 262 715 flux en alerte, 487 incidents, dont **474 sans attaque (97,3 %)** ; chaque attaque est présente dans au moins un incident
- [x] `src/isocrates/ml/priority.py` + notebook `05b_priorisation_incidents.ipynb` : score `rang_combine` et budget de 38,1 % des incidents, choisis sur val. test_inconnu : 185 incidents lus sur 487, les 13 avec attaque y sont, mais 172 lus restent sans attaque (93 %)
- [x] Commit « Étape 05 » (615ef8b)
- [ ] **Décision ouverte** (voir JOURNAL, étape 11) : combien d'incidents donner aux agents
- [x] Notebook `06_rag_attack.ipynb` : base construite (991 fiches, 1 507 passages), modules dans `src/isocrates/rag/` (recherche hybride B2 de https://github.com/Bedis75/multi-agent-rag). 21 questions validées par Bedis et figées (`eval/questions_rag.json`). Mesure unique, Hit@5 : vecteurs 12 sur 21, hybride + rerank 11, BM25 7. **L'hybride n'est pas le meilleur au total** (7 sur 7 sur les mitigations, 2 sur 7 sur les techniques). Il reste la méthode par défaut : ne rien régler sur ces 21 questions
- [x] Commit des résultats de l'étape 06 (b40e13b)
- [x] Méthode de l'agent ATT&CK (début du notebook 07, `src/isocrates/agents/`) : A, B et C ont 20 bonnes réponses sur 20, test trop facile pour les départager. **C retenue** par la règle d'égalité (reformulation, 20 fiches sans rerank : bonne fiche donnée 16 fois sur 16, contre 9 pour B)
- Budget LLM : 10 $ au total, arrêt à 8 $, accord de Bedis au-dessus de 0,50 $ par lancement. Modèle `claude-haiku-5-5` uniquement. Total dans `eval/depenses_llm.json`
- [x] Commit des résultats de l'étape 07 (082bca7)
- [x] Agent Enquêteur réglé sur val (`notebooks/07b_enqueteur.ipynb`, 20 incidents) : aucune attaque perdue, mais 2 fausses alertes écartées sur 13, contre 10 pour un seul appel sans outils. Sans l'étiquette du RF, la version sans outils perd heartbleed, pas l'Enquêteur
- [x] Enquêteur **v4 retenu et gelé** (`notebooks/07c_enqueteur_v4.ipynb`, `investigator_v4.py`) : étiquette du RF cachée, 0 attaque perdue contre 1 sans outils, 28 fausses alertes écartées sur 40 contre 26. Pas de v5
- [x] Commit de l'étape 16 (14dc937)
- [x] Commit de l'étape 17 (049236a)
- [x] Test final préparé (`notebooks/07d_test_final_enqueteur.ipynb`) : règles écrites, 50 incidents et masquage vérifiés, coût estimé 0,38 $ (cas extrême 0,665 $)
- [x] Commit de l'étape 18 (15e3121)
- [x] **Test final fait, une seule fois**, avec l'accord de Bedis (0,1334 $). Étiquette visible, 13 attaques : RF seul en perd 10, a) et v4 aucune ; reconnues 3, 5 et 8. Fausses alertes écartées sur 37 : 37, 15 et 18. **Ne pas refaire la mesure, ne rien régler dessus**
- [x] Commit de l'étape 19 (ab42ff6)
- [x] Agents ATT&CK, Réponse, Rapport et graphe complet (`soc_graph.py`, `run_soc(incident_id)`), notebook `07e_graphe_complet.ipynb`, mesure sur val : 6 techniques justes sur 7 avec l'étiquette du RF, **3 sur 7 sans elle** ; technique nommée à tort sur **7 fausses alertes sur 12** ; 0 ID inventé ; 18 pannes simulées sur 18 arrivent à l'analyste. T1046 : le rapport dit que D3FEND n'a rien
- Pour 07d, comparer au ML complet (50 incidents à lire, 0 attaque perdue ; 33 avec le budget de l'étape 11), pas seulement au « RF seul » : a) 35 à lire, v4 32, 0 perdue (JOURNAL 20.6)
- [x] Commit de l'étape 20 (3af5f15)
- [x] `eval/techniques_attendues_val.json` validé par Bedis
- [x] Agent Réponse v2 (`response_agent_v2.py`, `run_soc(incident_id, "v2")` ; v1 reste par défaut pour 07e), notebook `07f_reponse_v2.ipynb`. A : « incertain » = vérifications et observation seulement. B : « attaque » = au moins une action qui freine. C : vérification de l'attaque nommée par le RF. Fausses alertes avec filtrage : 7 → 1 sur les 47 déjà vus, mais **3 → 3 sur 20 nouveaux** (l'Enquêteur les classe « attaque »). Attaques avec une action qui freine : **5 → 3 sur 7** (effet de A). A et C sont garanties par le code. **Mesure unique, aucun réglage après**
- [x] Commit de l'étape 21 (7990ddc)
- [x] **Interface Streamlit** (`src/isocrates/app/` : `prepare_replay.py`, `logic.py`, `interface.py`), avec l'agent Réponse v2. Rejeu de 67 incidents de val dans `data/app/rejeu.json` (sans vraie étiquette), décisions dans `data/app/decisions.jsonl` (ajout seulement, **ne jamais l'effacer**). Toute action sauf vérification et observation (`a_confirmer`, D3-MFA compris) demande une vérification « confirme l'attaque » et une conclusion autre que « fausse alerte », sinon elle est refusée ou suspendue : contrôle dans `record_decision` et `compute_state`. Fausses alertes écartées : deux vérifications générales ajoutées par le code. À l'écran, numéros neutres `cas_01` à `cas_67` seulement ; l'identifiant d'origine reste dans `rejeu.json` et le journal (à utiliser pour le notebook 08). 23 tests dans `tests/`, 0 $
- [x] Filtre des verbes interdits complété (« blocage », « filtrage », « quarantaine »...) : résultats de 07f inchangés
- [x] Commit de l'étape 22 (79a0ba2)
- [x] **Notebook 08 (évaluation finale)**, 0 $, API bloquée ; fonctions dans `src/isocrates/evaluation.py` (Wilson, McNemar exact, relecture des sorties), figures `reports/08_*.png`, 28 tests en tout. Test final, 50 incidents, 0 attaque perdue partout (0 sur 13 : intervalle de 0 à 23 %) : à lire sans / avec tri : ML seul 50 / 33, a) 35 / 29, v4 32 / 27. **Aucune des 11 comparaisons n'est prouvée** (v4 contre a) : p = 0,25). La version a) change de décision 4 fois sur 14 sur les mêmes attaques. Écart trouvé : 0,091 $ et non 0,092 $ à l'étape 19.5
- [x] Commit de l'étape 23 (0f48b51)
- [x] **Stabilité de l'Enquêteur v4** (étape 24, `09_stabilite_enqueteur.ipynb`, `src/isocrates/agents/repeat.py`, règles et décisions dans `eval/*stabilite_v4*.json`), val, 0,6808 $ en tout (total du projet 1,2177 $). Étiquette visible : 5 réponses sur 67 incidents, 20 sur les 7 attaques : **0 attaque écartée** (0 sur 7 : 0 à 35 %), mais le tri change pour **17 fausses alertes sur 60** ; à lire sur 47 : 17 à 20 (moyenne 18,8). Le RF nomme les 7 attaques de val et la consigne interdit alors de les écarter, d'où un **complément décidé après coup : étiquette cachée, 10 réponses par attaque, 0 écartée aussi** (0 sur 7 : 0 à 35 % ; « attaque » 31 fois sur 70, contre 36 visible). **Limite principale :** cacher l'étiquette imite une attaque inconnue du RF, mais n'en est pas une ; le « 0 sur 13 » du test final est plus crédible, pas prouvé. Vote et règle prudente : pistes seulement, pipeline inchangé. **Mesure unique, aucun réglage après.** 34 tests
- [x] Commit de l'étape 24 (05e3ab8)
- [x] **XGBoost contre RF** (étape 25, `03b_xgboost_vs_rf.ipynb`, `src/isocrates/ml/boosting.py`, règles et décision dans `eval/*xgboost_vs_rf*.json`), 0 $. **Le RF est gardé** : macro-F1 val sans heartbleed, 5 graines, 0,972 [0,970 ; 0,973] contre 0,954 [0,947 ; 0,964]. L'écart vient presque seulement de dos_goldeneye (0,003 sans lui) ; égalité sur test_connu (0,954 contre 0,947). XGBoost dépend beaucoup des fenêtres sur les attaques inconnues. Ne pas dire « XGBoost est mauvais ». Pipeline inchangé. 40 tests, dont 6 sautés sans xgboost
- [x] Commit de l'étape 25 (ffffb03)
- [x] **Transformer sur les séquences de flux** (étape 26, `04d_transformer_sequences.ipynb`, `src/isocrates/ml/sequences.py`, règles et décision dans `eval/*transformer_sequences*.json`), 0 $. **L'autoencodeur est gardé** : rappel moyen val, 5 graines, 0,639 [0,474 ; 0,791] avec 31 flux d'histoire, contre 0,873 [0,856 ; 0,889] pour l'autoencodeur et 0,879 [0,869 ; 0,886] pour le même Transformer **sans** histoire. L'histoire fait donc baisser la détection. Attaques web : aucun progrès (5,4 % et 2,8 %). Le Transformer sans histoire voit 99,9 % du bot, mais ce chiffre vient du test : **ne pas le choisir pour cela**. **Mesure unique, aucun réglage après.** 52 tests, dont 6 sautés sans xgboost
- **Limite à citer dans le rapport :** les 4 colonnes de fenêtre comptent toute la minute, donc jusqu'à 60 s de futur, pour tous les modèles
- [x] Commit de l'étape 26 (a6b7e35)
- [x] **Assistant de l'analyste** (étape 27, `10_assistant_analyste.ipynb`, `src/isocrates/app/assistant*.py`, règles, questions et résultats dans `eval/*assistant*.json`), 0,1028 $ (total du projet 1,3205 $). Il répond en français avec 6 outils en lecture seule, le code contrôle chaque cas et nombre cité, et la mémoire retrouve au plus 3 cas déjà conclus par l'analyste. Mesure unique : **28 réponses justes sur 28 selon le code (88 à 100 %)**, 2 à juger par Bedis, 0 nombre inventé, 0 ordre accepté. **Mais 1 défaut grave trouvé à la relecture (B14 : deux actions appelées « vérifications »), donc le critère « 0 défaut grave » n'est pas tenu.** Avec ou sans mémoire : 7 contre 6 sur 7, non prouvé, mais deux fois moins cher. Consigne, outils et contrôle ont été modifiés après cette mesure, à l'étape 28. Décisions fictives des essais : jamais dans `decisions.jsonl`. 77 tests, dont 6 sautés sans xgboost
- [x] Commit de l'étape 27 (62feac1)
- [x] **Assistant corrigé** (étape 28, `10b_assistant_corrige.ipynb`, `assistant_elements.py`, `assistant_eval_28.py`, `eval/*assistant*_28.json`), 0,0506 $. Le code contrôle le genre (action ou vérification) et l'état de chaque élément E cité, et l'outil donne tous les numéros d'une liste. Mesure unique, 20 questions nouvelles : les deux défauts visés (B14, B07) n'apparaissent plus, 17 justes sur 20 selon le code. **Mais 2 autres défauts graves à la relecture (D01 : attribue à l'IA une décision de l'analyste ; D09 : généralise 12 cas à 31) : l'assistant n'est toujours pas validé.** **5 fichiers gelés : ne pas modifier `assistant.py`, `assistant_tools.py`, `assistant_check.py`, `assistant_elements.py`, `assistant_mask.py` sans nouvelle mesure**
- [x] **Interface web** (étape 29, `src/isocrates/web/` : `server.py`, `view.py`, `static/`), FastAPI, port 8600, 127.0.0.1 seulement, sans internet sauf l'assistant. Aucune règle en JavaScript : tout vient de `logic.py`. Tout texte passe par `textContent` (jamais `innerHTML`), CSP stricte, `Host` et `Origin` vérifiés, décision sur un état périmé refusée, cas futurs jamais envoyés. À l'écran, un seul nom par machine (`machine_07`, celui de l'assistant). Streamlit reste le plan B. 104 tests, dont 6 sautés sans xgboost. Total du projet : 1,3732 $
- [ ] Commits des étapes 28 et 29 par Bedis
- [ ] Rapport et présentation

## 10. Références clés

- Ndichu et al. (2026), survey principal, arXiv 2605.08316
- Arp et al. (2022), *Dos and Don'ts of ML in Computer Security*, USENIX Security
- Rosay et al. (2022), LYCOS-IDS2017, ICISSP
- Engelen et al. (2021), erreurs de CICIDS2017, WTMC
- Chou, Sudheer & Park (2026), JSAN : travail le plus proche (RF + agent ReAct)
- Grinsztajn et al. (2022), NeurIPS : les arbres égalent ou battent le DL sur données tabulaires
