# Journal de travail · ISOCRATES

> **À l'IA qui lit ce fichier.** Ce journal décrit, étape par étape, ce que Claude Code a fait dans le dépôt ISOCRATES pour Bedis (étudiant en M2 Data Science). Ton rôle est de **lui expliquer** ce travail clairement, en français, sans supposer qu'il connaît déjà tous les termes : le pourquoi de chaque choix, ce que montrent les chiffres et ce qui reste à décider. Les chiffres cités ici ont tous été réellement obtenus en exécutant le code : n'en invente pas d'autres.

## Contexte en bref

- **Projet :** ISOCRATES, un SOC (centre de surveillance de sécurité) « intelligent ». Le machine learning détecte les attaques dans le trafic réseau, des agents LLM les expliquent, un analyste humain décide. Projet de classe, rendu fin novembre 2026.
- **Données :** LYCOS-IDS2017, une version corrigée du jeu CICIDS2017. Cinq fichiers CSV, un par jour (lundi → vendredi, 3 → 7 juillet 2017). Chaque ligne est un **flux réseau** (une connexion entre deux machines) décrit par 77 caractéristiques numériques et une étiquette (`benign` = normal, ou le nom d'une attaque).
- **Règle centrale :** le découpage des données est **temporel**. On entraîne sur le passé (lundi, mardi, mercredi) et on teste sur le futur (jeudi, vendredi), jamais en mélangeant au hasard, sinon les scores sont artificiellement bons (Arp et al., 2022).
- **Environnement :** Python 3.11, conda `isocrates`, WSL2, 9,7 Go de RAM.
- Le détail complet du projet est dans `CLAUDE.md`.

---

## Étape 1 · 21 octobre 2026 · Lecture du cadre et vérifications préalables

**Ce qui a été fait :**
1. Lecture de `CLAUDE.md` (architecture, règles méthodologiques, planning).
2. Vérification de `data/processed/` : le dossier était déjà vide. Il devait l'être, car un ancien script (`explore.py`) y avait écrit des fichiers Parquet faussés (voir ci-dessous).
3. Vérification de **l'unité de la colonne `timestamp`** sur les 5 fichiers.

**Pourquoi vérifier `timestamp` :** on doit construire plus tard des caractéristiques sur des fenêtres de 60 secondes. Si on se trompe d'unité (secondes, millisecondes ou microsecondes), toutes les fenêtres sont fausses. De plus, l'ancien script convertissait `timestamp` en `float32` : ce type n'a qu'environ 7 chiffres significatifs, alors que les timestamps en ont 16, ce qui arrondit les temps d'environ 2 minutes.

**Résultat :**
- `timestamp` est en **microsecondes** depuis le 1er janvier 1970 (temps Unix), en UTC. Exemple : `1499082997567312` correspond au lundi 3 juillet 2017, 11:56:37 UTC.
- Lues en `float64`, les valeurs restent exactes (elles sont sous 2⁵³, limite des entiers exacts en float64).
- Les lignes de chaque fichier sont déjà **triées** dans l'ordre chronologique.
- L'heure locale du banc d'essai (au Canada) est UTC−3 : chaque journée va d'environ 9 h à 17 h, heure locale.
- **Jeudi ne dure que 3 heures** (9 h → 12 h locale) : les auteurs ont retiré l'après-midi, qui contenait l'attaque « infiltration ».
- `flow_duration` est aussi en microsecondes (maximum 120 s, la durée au-delà de laquelle un flux est coupé).

| Jour | Début (UTC) | Fin (UTC) | Durée |
|---|---|---|---|
| Lundi | 11:56 | 20:01 | 8 h 05 |
| Mardi | 11:53 | 20:00 | 8 h 07 |
| Mercredi | 11:42 | 20:08 | 8 h 25 |
| Jeudi | 11:59 | 14:59 | 3 h 01 |
| Vendredi | 11:59 | 20:02 | 8 h 03 |

**Fichier modifié :** `CLAUDE.md` (section « État actuel »).

---

## Étape 2 · 21 octobre 2026 · Module de chargement et notebook 01 (exploration)

### 2.1 Fichier créé : `src/isocrates/ml/data.py`

Code réutilisable que tous les notebooks importent, pour toujours charger les données de la même façon.

- `DAYS` : dictionnaire jour → (fichier CSV, rôle). `lun`, `mar`, `mer` : `train/val` ; `jeu`, `ven` : `test`.
- `ID_COLS` : colonnes **jamais** utilisées comme entrées du modèle : `flow_id`, `src_addr`, `src_port`, `dst_addr`, `timestamp`, `label`.
- `feature_columns(cols)` : renvoie les 77 colonnes utilisables comme caractéristiques (dont `dst_port` et `ip_prot`).
- `load_day("lun")` : charge un jour avec les bons types :
  - `timestamp` en `float64` (jamais `float32`) ;
  - les caractéristiques en `float32`, pour économiser la RAM (environ 150 à 225 Mo par jour) ;
  - les adresses IP en texte et `label` en catégorie.

### 2.2 Fichier créé : `notebooks/01_donnees_lycos.ipynb`

Il est exécuté de bout en bout, avec ses sorties visibles. Il contient :

1. **Liste des colonnes :** 83 au total, dont 6 identifiants ou cible et 77 caractéristiques.
2. **Qualité, jour par jour :** valeurs manquantes, infinies, doublons. Le notebook charge un jour à la fois pour ménager la RAM.
3. **Répartition des classes** par jour.
4. **Vérification clé :** aucune attaque du test n'apparaît dans train/val.
5. **Chronologie :** nombre de flux d'attaque par minute, pour chaque jour.
6. **Aperçu du découpage 80/20 :** dans quel ensemble tombe chaque attaque.
7. **Caractéristiques constantes** (inutiles pour un modèle).
8. **IP sources des attaques,** pour justifier leur exclusion des caractéristiques.
9. **Cellule « Observations »,** qui résume les points ci-dessous.

### 2.3 Figures créées (`reports/`, PNG à 150 dpi)

- `01_attaques_par_jour.png` : carte de chaleur classe × jour avec le nombre de flux dans chaque case (couleur en échelle log).
- `01_chronologie_attaques.png` : 5 graphiques, un par jour. En gris, le trafic total par minute ; en points colorés, chaque attaque.

### 2.4 Résultats obtenus

**Qualité :** 1 837 498 flux, **0** valeur manquante, **0** infinie, **0** doublon. Les « 11 doublons » signalés auparavant venaient vraisemblablement de l'arrondi `float32` du timestamp, qui rendait identiques des lignes en réalité distinctes.

**Classes :**

| Classe | lun | mar | mer | jeu | ven |
|---|---|---|---|---|---|
| benign | 367 181 | 312 675 | 318 933 | 110 448 | 286 438 |
| ftp_patator | | 4 003 | | | |
| ssh_patator | | 2 959 | | | |
| dos_hulk | | | 158 988 | | |
| dos_goldeneye | | | 6 765 | | |
| dos_slowloris | | | 5 674 | | |
| dos_slowhttptest | | | 4 866 | | |
| heartbleed | | | 11 | | |
| webattack_bruteforce | | | | 1 360 | |
| webattack_xss | | | | 661 | |
| webattack_sql_injection | | | | 12 | |
| portscan | | | | | 160 106 |
| ddos | | | | | 95 683 |
| bot | | | | | 735 |

- Il y a 441 823 attaques au total (24 % des flux), très déséquilibrées : de 160 106 flux (portscan) à 11 flux (heartbleed). Il faut donc des métriques **par classe**.
- **Aucune attaque du test n'existe en train/val.** Le modèle supervisé (Random Forest) ne peut donc pas les reconnaître par leur nom : c'est voulu, et c'est le rôle du détecteur d'anomalies (autoencodeur) de les attraper.

**Fuite par adresse IP :** 12 classes d'attaque sur 13 viennent d'une seule IP, `172.16.0.1`, la passerelle de l'attaquant. Cette IP n'émet que 1 383 flux normaux contre 441 088 flux d'attaque. Un modèle qui verrait l'IP apprendrait « 172.16.0.1 = attaque » au lieu d'apprendre le comportement réseau, et ses scores seraient trompeurs. Les IP sont donc exclues des caractéristiques. Seule l'attaque `bot` vient de 5 postes internes (`192.168.10.x`), dont le trafic est surtout normal.

**Colonnes inutiles :** `flag_urg`, `fwd_flag_urg` et `bwd_flag_urg` valent toujours 0. Elles seront à retirer dans le notebook 02.

**Fenêtres horaires des attaques** (heure locale, entre les quantiles 1 % et 99 % pour écarter les flux isolés) :

| Jour | Attaque | De | À |
|---|---|---|---|
| mar | ftp_patator | 09:19 | 10:19 |
| mar | ssh_patator | 14:09 | 15:10 |
| mer | dos_slowloris | 09:48 | 10:09 |
| mer | dos_slowhttptest | 10:15 | 10:33 |
| mer | dos_hulk | 10:43 | 11:00 |
| mer | dos_goldeneye | 11:10 | 11:18 |
| mer | heartbleed | 15:12 | 15:31 |
| jeu | webattack_bruteforce | 09:21 | 09:59 |
| jeu | webattack_xss | 10:15 | 10:34 |
| jeu | webattack_sql_injection | 10:40 | 10:42 |
| ven | bot | 10:05 | 11:00 |
| ven | portscan | 14:51 | 15:23 (premiers flux épars dès 13:05) |
| ven | ddos | 15:56 | 16:16 |

Quelques flux sont étiquetés hors de la fenêtre principale, par exemple 4 flux `dos_slowloris` à 9 h 01 et 14 h 24.

### 2.5 Problème découvert : la validation n'a presque pas d'attaques

La règle prévoit : train = les 80 % les plus anciens de lundi, mardi et mercredi ; val = les 20 % les plus récents. Or les attaques ont lieu surtout le matin, donc presque toutes tombent dans train. Le notebook a testé deux lectures de la règle :

| Lecture | Coupure (heure locale) | Attaques en validation |
|---|---|---|
| 80/20 **par jour** | lun 15:15, mar 15:22, mer 14:34 | seulement 11 heartbleed |
| 80/20 **global** (3 jours bout à bout) | mercredi 10:59 | 6 765 goldeneye, 8 581 hulk, 11 heartbleed, 3 slowloris ; aucun ftp, ssh ni slowhttptest |

**Conséquence :**
- Pour l'autoencodeur et l'Isolation Forest, il n'y a pas de problème : leur seuil se calcule sur le trafic normal de la validation.
- Pour le Random Forest et le MLP, on ne peut pas régler les modèles sur la validation telle quelle, puisque la plupart des attaques connues n'y figurent pas.

**Proposition de Claude (non encore validée) :** un découpage temporel **par classe**. Pour chaque classe, les 80 % de flux les plus anciens vont en train et les 20 % les plus récents en val. Le découpage reste temporel, sans mélange aléatoire, et chaque attaque connue apparaît en validation. Cela modifie la règle 1 de `CLAUDE.md` : à valider avec la professeure, ou au moins à justifier dans le rapport.

**Fichier modifié :** `CLAUDE.md`. Les points de données (0 doublon, colonnes URG, fuite IP) et l'avancement y sont mis à jour, et la décision ouverte y est notée.

---

## Étape 3 · 2 novembre 2026 · Décision sur le découpage, puis notebook 02 (préparation)

### 3.1 Décision prise par Bedis

Le **découpage temporel par classe** proposé à l'étape 2 (voir 2.5) est retenu :
- pour chaque attaque connue (lundi → mercredi), ses 80 % de flux les plus anciens vont en **train** et ses 20 % les plus récents en **validation** ;
- le trafic normal (`benign`) est coupé 80/20 dans chaque jour ;
- le **test** reste jeudi + vendredi en entier.

On ne mélange jamais au hasard, et pour chaque classe la validation est toujours *après* l'entraînement. La règle 1 de `CLAUDE.md` a été réécrite en conséquence. Ce changement reste à justifier dans le rapport.

### 3.2 Fichier créé : `src/isocrates/ml/prepare.py`

- `add_window_features(df)` : ajoute 4 **caractéristiques de fenêtre**. Pour chaque flux, on regarde tous les flux émis par **la même IP source pendant la même minute** :
  - `w_conn` : combien de connexions ;
  - `w_dst_ports` : combien de ports de destination différents (un scan de ports en touche des centaines) ;
  - `w_dst_hosts` : combien de machines différentes contactées ;
  - `w_rst_rate` : la part de flux contenant un paquet RST (connexion refusée ou coupée, typique d'un scan).

  Les minutes sont des fenêtres **fixes** (de hh:mm:00 à hh:mm:59), calculées jour par jour. L'IP source sert ici seulement à regrouper : elle n'est jamais donnée au modèle.
- `temporal_split(df)` : renvoie « train » ou « val » pour chaque flux, selon la règle 3.1.
- `constant_columns(df, cols)` : trouve les colonnes qui ont une seule valeur. On l'applique sur train uniquement, car on ne doit rien décider en regardant la validation ou le test.
- `model_features(dropped)` : liste finale des caractéristiques données aux modèles.
- `save_split(...)` : écrit les fichiers Parquet et `features.json`.

### 3.3 Fichier créé : `notebooks/02_preparation.ipynb`

Il charge lundi, mardi et mercredi avec leurs fenêtres, découpe train/val, vérifie l'ordre temporel, retire les colonnes constantes, prépare le test (jeudi + vendredi), trace une figure, contrôle les données et exporte le tout.

**Fichiers produits** (non versionnés, car `data/` est dans `.gitignore`) :
- `data/processed/train.parquet` (129 Mo), `val.parquet` (33 Mo), `test.parquet` (73 Mo). Chacun contient les identifiants (`day`, `flow_id`, IP, ports, `timestamp`, `label`) et les 78 caractéristiques.
- `data/processed/features.json` : la liste des 78 caractéristiques et la description du découpage.

**Figure :** `reports/02_fenetres_par_classe.png`. Ce sont des boîtes à moustaches des 4 caractéristiques de fenêtre pour chaque classe, en gris pour le benign, en bleu pour les attaques connues (train/val) et en orange pour les attaques inconnues (test).

### 3.4 Résultats obtenus

| Ensemble | Flux | dont attaques | Classes d'attaque | Jours |
|---|---|---|---|---|
| train | 945 640 | 146 610 | 7 | lun, mar, mer |
| val | 236 415 | 36 656 | 7 | lun, mar, mer |
| test | 655 443 | 258 557 | 6 | jeu, ven |

- La somme fait bien 1 837 498 flux : aucun n'est perdu.
- Chaque attaque connue a exactement 20 % de ses flux en validation. Heartbleed fait exception avec 8 flux en train et 3 en val, trop peu pour une mesure fiable.
- **Contrôle automatique réussi :** pour chaque groupe, le premier flux de validation est postérieur au dernier flux d'entraînement.
- `flag_urg`, `fwd_flag_urg` et `bwd_flag_urg` sont retirées, car elles sont constantes sur train. Il reste **78 caractéristiques** (74 de flux + 4 de fenêtre).
- Après relecture des fichiers, `timestamp` est bien resté en `float64`.

**Ce que montrent les fenêtres** (médianes par classe) :

| Classe | w_conn | w_dst_ports | w_dst_hosts | w_rst_rate |
|---|---|---|---|---|
| benign | ≈ 247 | 4 | ≈ 33 | ≈ 0,001 |
| ftp_patator / ssh_patator | 66 / 50 | 1 | 1 | 0 |
| webattack_xss / bruteforce (test) | 35 | 1 | 1 | 0 |
| bot (test) | 19 | 4 | 5 | 0 |
| ddos (test) | 4 903 | 1 | 1 | 0 |
| dos_hulk | 9 688 | 1 | 1 | 0 |
| portscan (test) | 43 868 | **997** | 1 | **0,99** |

- **Portscan est très facile à repérer** grâce aux fenêtres : près de 1 000 ports différents par minute et presque toujours un RST.
- **DDoS ressemble à dos_hulk** (des milliers de connexions par minute vers un seul port). Le Random Forest devrait donc au moins le classer comme « attaque », même avec un mauvais nom.
- **Les attaques web ressemblent aux attaques patator** (quelques dizaines de connexions par minute vers un seul port) : risque de confusion.
- **Bot ressemble au trafic normal :** c'est probablement l'attaque la plus difficile à détecter.
- Un grand `w_conn` n'est pas à lui seul un signe d'attaque, car beaucoup de sources normales sont des serveurs très actifs.

**Limites à citer dans le rapport :**
1. La validation benign vient de la fin de journée, alors que la validation d'une attaque vient de la fin de cette attaque (souvent le matin). Les deux ne correspondent donc pas aux mêmes heures.
2. Les fenêtres sont fixes et non glissantes : une rafale à cheval sur deux minutes est coupée en deux.

**Aucune normalisation (scaler) ici.** Elle sera ajustée sur train dans les notebooks 03 et 04, pour ne rien apprendre du test.

**Fichiers modifiés :** `CLAUDE.md` (règle 1 réécrite, état d'avancement, planning).

---

## Étape 4 · 3 novembre 2026 · Code simplifié en « code d'étudiant »

**Demande de Bedis :** tout le code doit pouvoir être compris et expliqué à la professeure par un étudiant de M2 Data Science. Il doit donc être simple et lisible, sans astuces, avec les mêmes résultats.

**Ce qui a été fait :**
- `src/isocrates/ml/data.py`, `prepare.py` et `supervised.py` sont réécrits avec des boucles `for` simples, des variables intermédiaires nommées, une docstring par fonction et des commentaires en français qui expliquent le *pourquoi*. Les lambdas, les chaînes de méthodes pandas et le pipeline sklearn ont été retirés.
  - Exemple, le découpage train/val (`temporal_split`) se lit maintenant comme une recette : « pour chaque groupe (une attaque, ou le benign d'un jour), je trie les flux par temps ; les premiers 80 % vont en train, le reste en val ».
  - Exemple, la mise à l'échelle du MLP : avant, elle était cachée dans un pipeline ; maintenant ce sont deux lignes visibles, `signed_log(X)` puis `StandardScaler`.
- Les notebooks 01 et 02 sont réécrits dans le même style et relancés.
- **Vérification :** une empreinte (hash) des fichiers `train/val/test.parquet` a été calculée avant et après la réécriture. Elle est **identique**, donc les données produites sont exactement les mêmes. Tous les chiffres des notebooks 01 et 02 sont inchangés.
- La règle « style code d'étudiant » est ajoutée dans `CLAUDE.md` (section 6), pour toutes les prochaines étapes.

---

## Étape 5 · 3 novembre 2026 · Notebook 03 : Random Forest vs MLP, explications SHAP

> **Note du 4 novembre :** les chiffres et le choix de cette étape viennent de l'ancien découpage 80/20. Ils sont remplacés par ceux de l'étape 6. En particulier, le RF n'est plus meilleur que le MLP sur val.

### 5.1 Notions utiles

- **Random Forest (RF) :** un ensemble de 100 arbres de décision. Chaque arbre pose une suite de questions du type « `w_conn` > 500 ? », et la forêt vote. C'est le modèle de référence sur les données en tableau.
- **MLP (perceptron multicouche) :** un petit réseau de neurones. Il a besoin de données à la même échelle. On applique donc d'abord `sign(x)·log(1+|x|)`, qui écrase les valeurs énormes comme les débits ou les durées en microsecondes, puis une standardisation (moyenne 0, écart-type 1) calculée sur train seulement.
- **Époque :** un passage complet du MLP sur toutes les données d'entraînement.
- **Précision / rappel / F1, par classe :**
  - la précision répond à « quand le modèle dit X, a-t-il raison ? » ;
  - le rappel répond à « parmi les vrais X, combien en trouve-t-il ? » ;
  - le F1 est la moyenne harmonique des deux.
- **Macro-F1 :** la moyenne des F1 des 8 classes. Une petite classe compte autant qu'une grande, donc on ne peut pas tricher en ne réussissant que le benign.
- **Poids de classe :** ils donnent plus d'importance aux flux des classes rares pendant l'apprentissage.
- **SHAP :** une méthode qui calcule, pour un flux donné, combien chaque caractéristique a poussé le modèle vers une classe (valeur positive) ou l'en a éloigné (valeur négative). `TreeExplainer` est sa version exacte et rapide pour les forêts d'arbres.

### 5.2 Fichiers

- **Créé :** `src/isocrates/ml/supervised.py`. On y trouve le chargement des Parquet (`load_sets`), `signed_log`, les poids de classe (`sqrt_balanced_weights`), l'entraînement du RF (`fit_rf`) et du MLP (`fit_mlp`), les tableaux de métriques (`per_class_report`, `detection_by_class`) et la sauvegarde des modèles.
- **Créé :** `notebooks/03_supervise_rf_mlp.ipynb`, exécuté de bout en bout (environ 16 min).
- **Figures :**
  - `reports/03_mlp_epoques.png` : courbes d'apprentissage du MLP ;
  - `reports/03_confusion_val.png` : matrices de confusion sur val ;
  - `reports/03_detection_test.png` : détection par classe sur le test ;
  - `reports/03_shap_global.png` : caractéristiques les plus influentes par classe ;
  - `reports/03_shap_exemple.png` : explication d'une alerte.
- **Modèles :** `models/rf.joblib` (0,8 Mo) et `models/mlp.joblib` (0,3 Mo, avec son scaler). Ils ne sont pas versionnés dans Git.

### 5.3 Méthode

1. **RF :** 6 essais, avec une profondeur maximale de 10, 20 ou illimitée, et avec ou sans poids de classe. On garde celui qui a le meilleur macro-F1 sur **val**.
2. **MLP :** 3 tailles de réseau (64-32, 128-64, 256-128), 20 époques chacune. Après chaque époque, on mesure le macro-F1 sur val et on garde la meilleure époque. On n'utilise pas l'arrêt automatique de sklearn, car il tirerait sa validation **au hasard**, ce qui est interdit.
3. **Déséquilibre :** chaque flux du MLP reçoit un poids égal à la racine carrée du poids « balanced » de sklearn. Le poids « balanced » pur donnerait plus de 10 000 aux 8 flux heartbleed et ferait diverger l'apprentissage.
4. **Test (attaques jamais vues) :** les modèles ne peuvent pas donner le bon nom, puisqu'ils ne connaissent pas ces attaques. On mesure donc seulement la **détection**, c'est-à-dire la part des flux classés comme « une attaque quelconque ».

### 5.4 Résultats obtenus

**Réglages :** RF avec une profondeur de 10 et sans poids de classe (macro-F1 val **0,968**). MLP 128-64 à l'époque 16 (macro-F1 val **0,964**).

**Val (attaques connues), F1 par classe :**

| Classe | RF | MLP |
|---|---|---|
| benign | 1,000 | 1,000 |
| dos_goldeneye | 0,997 | 0,996 |
| dos_hulk | 1,000 | 1,000 |
| dos_slowhttptest | 0,896 | 0,870 |
| dos_slowloris | 0,884 | 0,861 |
| ftp_patator | 1,000 | 1,000 |
| heartbleed (3 flux) | 1,000 | 1,000 |
| ssh_patator | 0,967 | 0,983 |

Le point faible commun est dos_slowloris, pris pour dos_slowhttptest dans 19 % (RF) à 24 % (MLP) des cas : ce sont deux attaques « lentes » très proches.

**Test (attaques inconnues), part des flux détectés comme attaque :**

| Classe | RF | MLP |
|---|---|---|
| ddos | 98,6 % | 100 % |
| webattack_xss | 0,2 % | 99,7 % |
| webattack_bruteforce | 0 % | 94,0 % |
| webattack_sql_injection | 0 % | 16,7 % (2 sur 12) |
| portscan | 0 % | 0 % |
| bot | 0 % | 0 % |
| benign (fausses alertes) | 1 flux sur 396 886 | 46 flux (0,012 %) |

- Le RF range la DDoS sous « dos_hulk », un nom faux mais une alerte utile.
- **Le MLP généralise mieux aux attaques web.** Une hypothèse, non démontrée : un arbre ne peut répondre qu'avec des zones vues pendant l'entraînement, alors que les frontières d'un réseau de neurones se prolongent au-delà.
- **Portscan et bot échappent aux deux modèles.** C'est le rôle du détecteur d'anomalies (notebook 04).

**SHAP :**
- Les caractéristiques de fenêtre sont parmi les plus utilisées : `w_conn` pour dos_hulk et goldeneye, `w_dst_hosts` pour presque toutes les classes.
- Pour ftp et ssh_patator, c'est `dst_port` (ports 21 et 22) qui compte le plus. Cette règle est simple mais fragile si l'attaquant change de port.
- **Exemple d'alerte :** seuls 35 flux de portscan sur 160 106 sont signalés par le RF. Celui qui est expliqué est appelé « dos_goldeneye » (probabilité 0,45), surtout à cause de son grand `w_conn`, alors que `w_dst_ports` = 999 tire dans l'autre sens. **Leçon :** pour une attaque inconnue, l'étiquette du RF n'est qu'un indice, et les agents devront la présenter comme telle.

**Choix pour la suite :** on garde le **RF** dans le pipeline, pour son meilleur macro-F1 sur val, ses fausses alertes plus rares, sa vitesse et l'explication exacte qu'en donne SHAP. La meilleure généralisation du MLP est un résultat à présenter dans la comparaison.

**Corrections en cours de route :**
- Un premier tirage de l'échantillon SHAP était mal fait : pandas alignait des étiquettes par position au lieu de les aligner par index. Il est remplacé par une boucle simple qui tire 100 flux par classe.
- Les autres chiffres ne changent pas.

**Fichiers modifiés :** `CLAUDE.md` (état d'avancement).

---

## Étape 6 · 4 novembre 2026 · Ajout d'un « test connu » : découpage 70/15/15

### 6.1 Décision de Bedis et raison

**Problème :** les performances sur les attaques connues étaient mesurées sur la validation. Or la validation sert aussi à choisir les réglages (profondeur du RF, taille du MLP, meilleure époque). On choisit ce qui marche le mieux sur ces flux-là, donc le score obtenu est un peu optimiste. Il faut une mesure sur des flux qui n'ont servi à aucun choix. Mais LYCOS ne rejoue aucune attaque un autre jour : jeudi et vendredi ne contiennent que des attaques inconnues.

**Solution :** garder 15 % des flux les plus récents de lundi, mardi et mercredi comme **test connu**.

| Ensemble | Contenu | Rôle |
|---|---|---|
| train | 70 % les plus anciens de chaque attaque ; benign 70 % dans chaque jour | apprendre |
| val | 15 % suivants | choisir les réglages |
| test_connu | 15 % les plus récents | mesure finale des attaques connues, **une seule fois** |
| test_inconnu | jeudi + vendredi en entier | détection des attaques jamais vues |

On ne mélange jamais au hasard : dans chaque groupe, val vient après train et test_connu après val. Le code le vérifie avec un `assert`.

### 6.2 Fichiers

- **Modifiés :** `src/isocrates/ml/prepare.py` (`temporal_split` en 3 parties, nouvelle fonction `split_groups`) et `src/isocrates/ml/supervised.py` (`load_sets`, nouvelle fonction `macro_f1_without`).
- **Modifiés et relancés :** `notebooks/02_preparation.ipynb` et `notebooks/03_supervise_rf_mlp.ipynb`.
- **Données :** `data/processed/train.parquet`, `val.parquet`, `test_connu.parquet`, `test_inconnu.parquet` et `features.json`. L'ancien `test.parquet` est supprimé, après avoir vérifié qu'il était identique à `test_inconnu.parquet`.
- **Figure ajoutée :** `reports/03_confusion_test_connu.png`. Les autres figures des notebooks 02 et 03 sont régénérées.
- **Modèles :** `models/rf.joblib` et `models/mlp.joblib` sont remplacés.
- **Modifié :** `CLAUDE.md` (règles 1, 5 et 7, état d'avancement).

### 6.3 Résultats du découpage

| Ensemble | Flux | dont attaques |
|---|---|---|
| train | 827 434 | 128 283 |
| val | 177 308 | 27 490 |
| test_connu | 177 313 | 27 493 |
| test_inconnu | 655 443 | 258 557 |

- La somme fait bien 1 837 498 flux.
- La garantie temporelle est vérifiée pour les 10 groupes.
- `test_inconnu` a la même empreinte (hash) que l'ancien `test` : il n'a pas changé.
- Toujours 78 caractéristiques. Les colonnes constantes et le scaler sont décidés sur train seulement.

### 6.4 Heartbleed

Heartbleed n'a que 11 flux : 7 en train, 2 en val, 2 en test_connu. Avec 2 flux, son F1 ne peut valoir que 0, 0,67 ou 1. Il est donc **gardé, mais exclu du macro-F1 de test_connu**, et le notebook le dit clairement. Sa ligne reste affichée à titre indicatif.

Le critère de choix sur val reste le macro-F1 des 8 classes, heartbleed compris. Il a été fixé avant de calculer toute prédiction sur test_connu : une grille a d'abord été lancée sur val seule, sans charger test_connu.

### 6.5 Résultats des modèles

**Réglages choisis sur val :** RF de profondeur 20, sans poids de classe ; MLP (128, 64) à l'époque 9.

**Macro-F1 (sans heartbleed pour pouvoir comparer) :**

| | Val | test_connu | Écart |
|---|---|---|---|
| RF | 0,9722 | **0,9574** | −0,015 |
| MLP | 0,9743 | **0,9334** | −0,041 |

La val était bien optimiste, comme attendu. Le classement s'inverse : le MLP était très légèrement devant sur val, le RF est devant sur test_connu.

**F1 par classe :**

| Classe | RF ancien (val) | RF val | RF test_connu | MLP ancien (val) | MLP val | MLP test_connu |
|---|---|---|---|---|---|---|
| benign | 1,000 | 0,999 | 0,999 | 1,000 | 0,999 | 1,000 |
| dos_goldeneye | 0,997 | 1,000 | 0,997 | 0,996 | 0,993 | 0,996 |
| dos_hulk | 1,000 | 1,000 | 0,997 | 1,000 | 1,000 | 0,997 |
| dos_slowhttptest | 0,896 | 0,835 | 0,875 | 0,870 | 0,856 | 0,764 |
| dos_slowloris | 0,884 | 0,983 | **0,862** | 0,861 | 0,996 | **0,786** |
| ftp_patator | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| heartbleed (2-3 flux, non fiable) | 1,000 | 1,000 | 0,667 | 1,000 | 1,000 | 1,000 |
| ssh_patator | 0,967 | 0,989 | 0,972 | 0,983 | 0,977 | 0,991 |

L'ancienne val (les 20 % les plus récents) n'est pas la nouvelle val (de 70 à 85 %), donc la comparaison de ces colonnes est indicative.

**test_inconnu, part des flux signalés comme attaque :**

| Classe | RF ancien | RF nouveau | MLP ancien | MLP nouveau |
|---|---|---|---|---|
| ddos | 98,6 % | 97,7 % | 100 % | 99,9 % |
| webattack_xss | 0,2 % | 11,3 % | 99,7 % | 99,7 % |
| webattack_bruteforce | 0 % | 10,9 % | 94,0 % | 94,3 % |
| webattack_sql_injection | 0 sur 12 | 1 sur 12 | 2 sur 12 | 0 sur 12 |
| portscan | 35 flux | 55 flux | 0 % | 4 flux |
| bot | 0 % | 0 % | 0 % | 0 % |
| benign (fausses alertes) | 1 flux | 10 flux | 46 flux | 38 flux |

### 6.6 Ce qu'il faut retenir

1. **Le test connu a trouvé une faiblesse que la val cachait.** Le F1 de dos_slowloris passe de 0,983 à 0,862 pour le RF et de 0,996 à 0,786 pour le MLP. Sur test_connu, 199 flux slowloris sur 852 sont pris pour dos_slowhttptest par le RF, 289 par le MLP. Ces flux déclenchent quand même une alerte : seul le nom est faux.
2. **Le comportement change au cours d'une même attaque.** Sur val, le problème était ailleurs : 174 des 730 flux dos_slowhttptest passent pour du benign (RF).
3. **Le MLP généralise toujours mieux sur les attaques web inconnues.** Portscan et bot restent pour le notebook 04.

### 6.7 Corrections d'affirmations précédentes

- **« Le RF a le meilleur macro-F1 sur val »** (étape 5) n'est plus vrai : 0,9757 contre 0,9775 pour le MLP. Le RF reste dans le pipeline parce que l'architecture le prévoit et que SHAP TreeExplainer l'explique exactement, pas pour ses performances. On ne peut pas non plus s'appuyer sur test_connu pour choisir (règle 7).
- **« La profondeur 10 est la meilleure »** (étape 5) ne tient plus : sur la nouvelle val, la profondeur 20 fait mieux. Le grand écart observé avant (0,968 contre 0,939) venait vraisemblablement de heartbleed (3 flux en val), mais l'ancienne val n'existant plus, ce n'est pas vérifié.
- **« Le RF ne voit aucune attaque web »** dépendait du réglage : il en détecte maintenant environ 11 %.
- **La cellule Observations du notebook 03** était vide dans le commit de l'étape 03, contrairement à ce qui avait été annoncé. Elle est maintenant remplie.

### 6.8 Limites à citer dans le rapport

**Phrase de limite :** « Le test connu vient du même jour que l'entraînement et le suit immédiatement dans le temps, car LYCOS-IDS2017 ne rejoue aucune attaque un autre jour. Ses scores mesurent donc la suite d'une attaque déjà vue et sont plus faciles à obtenir que la détection d'une attaque rejouée un autre jour. »

Autres limites :
- La garantie temporelle vaut dans chaque groupe, pas entre groupes : le benign de test_connu vient de la fin de journée, alors que l'attaque vient souvent du matin.
- Les fenêtres sont calculées avant le découpage : deux flux de la même minute, de part et d'autre d'une coupure, partagent les mêmes valeurs `w_*`.

---

## Étape 7 · 4 novembre 2026 · PyTorch et notebook 04 : autoencodeur vs Isolation Forest

### 7.1 Notions utiles

- **Détecteur d'anomalies :** un modèle qui apprend seulement le trafic normal, puis signale ce qui n'y ressemble pas. Il n'a besoin d'aucun exemple d'attaque, c'est pourquoi il peut repérer des attaques jamais vues. En revanche, il ne donne pas leur nom.
- **Autoencodeur :** un réseau de neurones qui apprend à recopier son entrée en la faisant passer par un **goulot**, une couche étroite. Ici : 78 → 64 → 8 → 64 → 78. Il doit donc résumer le trafic normal. Un flux inhabituel est mal recopié, et son **erreur de reconstruction** sert de score d'anomalie.
- **Isolation Forest :** une forêt qui isole chaque flux par des coupures au hasard. Un flux anormal s'isole en peu de coupures, et reçoit donc un score élevé.
- **Seuil :** le score au-dessus duquel on lance une alerte. Ici, le 99e percentile du score sur le benign de val : par construction, 1 % de ce benign déclenche une alerte.
- **AUC :** mesure si les scores d'une attaque sont plus élevés que ceux du benign, sans dépendre du seuil. 1 = séparation parfaite, 0,5 = hasard.
- **Rappel moyen :** la moyenne des parts détectées de chaque classe d'attaque, chacune comptant autant.
- **Dans la boucle d'entraînement PyTorch (`fit_autoencoder`) :** pour chaque lot de flux, le réseau les recopie, on mesure l'erreur (`loss`), la rétropropagation calcule comment corriger chaque poids (`backward`), puis l'optimiseur Adam les met à jour (`step`).

### 7.2 Décision de Bedis et installation

Bedis a choisi PyTorch plutôt que sklearn, pour la valeur de cette compétence sur son CV. PyTorch 2.15.0 (version CPU) est installé dans l'environnement `isocrates`. Le test de bon fonctionnement passe, et le RF enregistré se recharge sans problème.

### 7.3 Fichiers

- **Créé :** `src/isocrates/ml/anomaly.py`. On y trouve la classe `Autoencoder`, `fit_autoencoder`, `reconstruction_error`, `fit_isolation_forest`, `isolation_score`, `threshold_from_benign`, `detection_table` et `mean_attack_recall`.
- **Créé :** `notebooks/04_anomalies_ae_if.ipynb`, exécuté de bout en bout.
- **Figures :** `reports/04_ae_courbes.png`, `04_detection_test_inconnu.png`, `04_scores_par_classe.png`.
- **Modèles :** `models/autoencoder.pt`, `autoencoder_meta.joblib`, `isolation_forest.joblib`, `anomaly_choice.joblib` (non versionnés dans Git).
- **Modifié :** `CLAUDE.md`. PyTorch y est marqué comme installé, et l'avancement est à jour. La phrase « le meilleur sur val/test est gardé » devient « le meilleur sur val », car elle contredisait la règle 7.

### 7.4 Protocole (fixé avant tout calcul)

1. Entraînement sur le **benign de train uniquement** : 699 151 flux.
2. Log signé et standardisation ajustés sur ces mêmes flux, pour l'autoencodeur.
3. Autoencodeur : goulot de 8, 16 ou 32, avec 20 époques, en gardant l'époque à la plus faible erreur sur le benign de val.
4. Isolation Forest : `max_samples` de 256 ou 4096.
5. Seuil de chaque modèle fixé sur le benign de val.
6. Choix des réglages et du modèle retenu **sur val**, par le rappel moyen sans heartbleed.
7. test_connu et test_inconnu servent seulement à mesurer.

Val ne contient que des attaques connues : rien ne garantissait donc que le modèle choisi soit aussi le meilleur sur les attaques inconnues.

### 7.5 Résultats obtenus

**Choix sur val :** autoencodeur, goulot 8.

| Goulot | Erreur val | Rappel moyen val |
|---|---|---|
| 8 (retenu) | 0,0206 | **0,874** |
| 16 | 0,0071 | 0,677 |
| 32 | 0,0020 | 0,836 |

Isolation Forest : 0,038 avec `max_samples` = 256, **0,255** avec 4096 (retenue).

**Rappel moyen :**

| | Val | test_connu | test_inconnu |
|---|---|---|---|
| Autoencodeur | 0,874 | 0,950 | 0,469 |
| Isolation Forest | 0,255 | 0,268 | 0,090 |

**test_inconnu, par classe :**

| Classe | Flux | Autoencodeur | AUC | Isolation Forest | AUC | RF (notebook 03) | MLP (notebook 03) |
|---|---|---|---|---|---|---|---|
| portscan | 160 106 | **100,0 %** | 0,999 | 0,5 % | 0,972 | 0,03 % | 0,002 % |
| ddos | 95 683 | **100 %** | 0,997 | 39,6 % | 0,981 | 97,7 % | 99,9 % |
| bot | 735 | **73,5 %** | 0,987 | 6,0 % | 0,649 | 0 % | 0 % |
| webattack_bruteforce | 1 360 | 5,4 % | 0,946 | 5,2 % | 0,696 | 10,9 % | **94,3 %** |
| webattack_xss | 661 | 2,7 % | 0,945 | 2,7 % | 0,686 | 11,3 % | **99,7 %** |
| webattack_sql_injection | 12 | 0 sur 12 | 0,940 | 0 sur 12 | 0,735 | 1 sur 12 | 0 sur 12 |
| benign (fausses alertes) | 396 886 | 1,53 % | | 1,19 % | | 10 flux | 38 flux |

**test_connu, autoencodeur :** dos_hulk 100 %, ftp_patator 100 %, dos_slowhttptest 99,9 %, ssh_patator 98,0 %, dos_slowloris 87,7 %, dos_goldeneye 84,3 % ; fausses alertes 0,99 %.

### 7.6 Ce qu'il faut retenir

1. **L'autoencodeur fait ce pour quoi il est là, en partie :** il attrape portscan, DDoS et la plupart du bot. La règle 6 du projet (« l'autoencodeur doit les attraper ») n'est donc **que partiellement remplie : il rate les attaques web**.
2. **Les attaques web passent entre les mailles de RF + autoencodeur.** Leur AUC est élevée (environ 0,94), mais leurs scores restent sous le seuil. Seul le MLP les détecte.
3. **Bot est fragile :** ses scores sont serrés juste autour du seuil, donc 73,5 % pourrait beaucoup changer avec un seuil un peu différent.
4. **Fausses alertes plus nombreuses que prévu :** 1,53 % au lieu de 1 % sur test_inconnu, soit 6 065 flux. Le trafic normal des autres jours s'éloigne un peu de celui appris. Le regroupement en incidents devra réduire cette charge.
5. **La précision de 97,7 % est flatteuse :** portscan et DDoS représentent 39 % des flux de test_inconnu. Avec moins d'attaques, comme dans un vrai réseau, elle serait bien plus basse.

### 7.7 Limites à citer dans le rapport

- **Une seule graine :** le rappel moyen n'évolue pas régulièrement avec le goulot (0,874, 0,677, 0,836). On ne sépare donc pas l'effet du goulot du hasard de l'entraînement.
- **Pas de plateau :** les 3 réseaux ont leur meilleure erreur à la dernière époque.
- **Critère de choix limité :** il ne repose que sur des attaques connues, celles de val.

---

## Étape 8 · 4 novembre 2026 · Vérification : le MLP triche-t-il ?

### 8.1 Question de Bedis

Sur test_inconnu, le MLP détectait 94 % des webattack_bruteforce et 99,7 % des webattack_xss. Bedis a trouvé ces chiffres suspects, puisqu'il cite une fourchette de 1 à 19 % pour un supervisé face à des attaques web jamais vues (Xu et Liu 2025, arXiv 2506.19877 ; **référence fournie par Bedis, non vérifiée ici, à contrôler avant de la citer**).

**Hypothèse testée :** un **raccourci** (*shortcut learning*), c'est-à-dire que le modèle apprend un détail facile au lieu de la vraie notion. Ici, il reconnaîtrait la machine de l'attaquant (pile TCP, rythme des outils) plutôt que le comportement d'attaque. Les attaques web et ssh/ftp_patator viennent en effet de la même machine, `172.16.0.1`.

### 8.2 Notions utiles

- **Importance par permutation :** on mélange une colonne et on regarde combien la détection baisse. Si elle baisse beaucoup, la colonne est décisive.
- **SHAP KernelExplainer :** version de SHAP qui marche pour tout modèle. Elle estime ce que chaque colonne apporte à la probabilité « attaque » d'un flux.
- **Graine :** le nombre qui fixe le hasard de l'entraînement. Changer de graine et comparer montre ce qui tient et ce qui vient du hasard.
- **Moyenne ± écart-type :** l'écart-type mesure la dispersion entre graines. Grand écart-type = résultat instable.

### 8.3 Fichiers

- **Créés :** `src/isocrates/ml/verification.py` et `notebooks/04b_verification_mlp.ipynb`.
- **Figures :** `reports/04b_colonnes_decisives.png`, `04b_mlp_sans_colonnes.png`, `04b_stabilite_autoencodeur.png`, `04b_mlp_par_epoque.png`.
- **Non versionné :** `models/04b_resultats.joblib` garde les résultats de chaque entraînement.
- **Modifiés :** `CLAUDE.md`, et une note de renvoi dans les observations des notebooks 03 et 04.

Aucun modèle du pipeline n'a changé. test_connu n'a pas été utilisé. test_inconnu a servi à mesurer, pas à choisir.

### 8.4 Méthode

**Prévu avant les calculs :**
- test direct sur le trafic normal de `172.16.0.1` (ajouté par Claude, non demandé par Bedis) ;
- colonnes décisives sur les flux web détectés ;
- MLP réentraîné (128, 64) sans colonnes TCP, sans rythme, sans les deux, et sans le top 15, avec 5 graines chacun ;
- stabilité de l'autoencodeur : goulots 8, 16 et 32, avec 5 graines chacun ;
- règle de lecture : chute si la détection moyenne passe sous 50 % **et** baisse de plus de 2 écarts-types.

**Ajouté après avoir vu les premiers résultats, donc à présenter comme tel :**
- MLP sans les 4 colonnes de fenêtre ;
- étude du trafic normal au profil « 1 machine, 1 port » ;
- suivi de la détection époque par époque.

LYCOS n'a ni colonne TTL ni options TCP. Seule la longueur d'en-tête en donne un indice indirect.

### 8.5 Résultats

**Colonnes décisives sur les flux web (part de l'importance SHAP) :** fenêtres de 60 s **63 %**, connexion TCP 14 %, taille et volume 14 %, destination 6 %, rythme 3 %. Les trois premières colonnes sont `w_dst_ports` (0,32), `w_dst_hosts` (0,30) et `fwd_pkt_hdr_len_min` (0,09, de type TCP). Le MLP range les attaques web surtout sous `dos_slowloris` (88 à 93 %).

**Retrait de colonnes, moyenne ± écart-type sur 5 graines :**

| Variante | Colonnes | bruteforce | xss | portscan |
|---|---|---|---|---|
| MLP complet | 78 | 75,3 % ± 37,8 | 79,2 % ± 42,7 | 0,0 % |
| Sans connexion TCP | 63 | 94,5 % ± 2,9 | 98,4 % ± 2,3 | 0,0 % |
| Sans rythme | 56 | 77,2 % ± 40,3 | 79,9 % ± 43,0 | 0,0 % |
| Sans TCP ni rythme | 41 | 81,0 % ± 29,6 | 82,0 % ± 39,0 | 0,0 % |
| Sans top 15 (diagnostic) | 63 | 0,0 % ± 0,0 | 1,1 % ± 1,5 | 99,8 % ± 0,1 |
| **Sans fenêtres 60 s (ajouté)** | 74 | **0,1 %** | **2,3 %** | 0,5 % |

**Le profil « 1 machine et 1 port par minute » :**

| Ensemble | Flux avec ce profil |
|---|---|
| Attaques de train | **128 283 sur 128 283 (100 %)** |
| Benign de train | 61 782 sur 699 151 (8,8 %) |
| Attaques web de test_inconnu | 2 033 sur 2 033 (100 %) |
| Benign de test_inconnu | 32 620 sur 396 886, dont **28 alertes (0,09 %)** |

**Trafic normal de la machine de l'attaquant :** le MLP signale 28 flux sur 415 (6,7 %), contre 10 sur 396 471 pour les autres machines. Le RF : 10 sur 415 (2,4 %), contre 0.

**Détection selon la règle d'arrêt du MLP complet :**

| Graine | Protocole (macro-F1 avec heartbleed) | Sans heartbleed | Époque 20 |
|---|---|---|---|
| 0 | époque 9 : 94,3 % / 99,7 % | époque 6 : 93,2 % / 98,2 % | 94,3 % / 99,7 % |
| 1 | époque 6 : 89,6 % / 99,4 % | époque 6 : 89,6 % / 99,4 % | 99,9 % / 99,8 % |
| 2 | **époque 1 : 7,9 % / 3,0 %** | époque 13 : 89,0 % / 99,4 % | 88,9 % / 99,7 % |
| 3 | époque 7 : 94,2 % / 99,4 % | époque 7 : 94,2 % / 99,4 % | 93,8 % / 99,7 % |
| 4 | époque 4 : 90,5 % / 94,7 % | époque 4 : 90,5 % / 94,7 % | 94,0 % / 99,4 % |

(chaque case : bruteforce / xss)

**Autoencodeur, 5 graines :**

| Goulot | Rappel moyen val | bot | bruteforce | xss | ddos | portscan | Fausses alertes |
|---|---|---|---|---|---|---|---|
| 8 (retenu) | 0,869 ± 0,072 | **48,0 % ± 33,6** | 5,2 % ± 0,3 | 2,7 % ± 0,0 | 100 % | 100 % | 1,4 % ± 0,1 |
| 16 | 0,720 ± 0,145 | 6,3 % ± 0,5 | 0,0 % | 2,2 % ± 1,2 | 100 % | 100 % | 1,3 % |
| 32 | 0,579 ± 0,156 | 6,0 % | 1,0 % ± 2,2 | 2,6 % ± 0,2 | 98,7 % ± 2,9 | 100 % | 1,2 % |

### 8.6 Conclusions, sans arrondir les angles

1. **La forme précise de l'hypothèse (pile TCP, rythme) n'est pas soutenue.** Retirer ces colonnes ne fait pas chuter la détection.
2. **Il y a pourtant une dépendance forte à une propriété du scénario.** La détection des attaques web repose sur les fenêtres : sans elles, elle tombe à 0,1 % et 2,3 % sur les 5 graines. Or **toutes** les attaques de train ont le profil « 1 machine, 1 port par minute », car elles ont été jouées ainsi dans le banc d'essai. Le MLP apprend donc en partie la façon dont les attaques ont été jouées. **Le 94 à 99,7 % ne doit pas être présenté comme une capacité générale à détecter les attaques web.**
3. **Ce n'est pas une règle simple pour autant.** 99,9 % du benign au même profil n'est pas signalé : le MLP combine ce profil avec d'autres colonnes.
4. **Ce n'est pas non plus une preuve que le MLP reconnaît la machine.** Viser une seule cible peut être un vrai comportement d'attaque. Le taux d'alerte plus fort sur le benign de `172.16.0.1` (6,7 %) va dans ce sens, mais ces flux partagent leurs fenêtres avec les attaques de la même minute. LYCOS ne permet pas de trancher, car toutes les attaques web viennent d'une seule source.
5. **L'instabilité venait surtout de l'arrêt à l'époque 1.** Dès que le réseau a dépassé les premières époques, la détection des attaques web est stable : bruteforce 91,3 % ± 2,3, XSS 98,2 % ± 2,0 avec un arrêt sans heartbleed. Le choix de l'époque à l'époque 1 pour la graine 2 vient de heartbleed (2 flux).
6. **Le 73,5 % de bot de l'autoencodeur n'est pas fiable :** 48,0 % ± 33,6, de 21,6 % à 94,3 %. Les autres chiffres sont stables : portscan et DDoS à environ 100 %, attaques web très basses.

### 8.7 Corrections de ce que Claude avait dit

- **« Le 94 à 99,7 % dépend du hasard de l'initialisation » :** en grande partie faux. Cet échec vient surtout de l'arrêt à l'époque 1, lié à heartbleed.
- **« La val ne permet pas de voir la différence » :** à nuancer. Le macro-F1 sans heartbleed choisit un bon modèle pour les 5 graines, mais cela n'a été constaté qu'en regardant test_inconnu.
- **La règle de chute fixée à l'avance a mal fonctionné.** L'écart-type du MLP complet (0,38) met le seuil de 2 écarts-types sous zéro : elle répond « pas de chute » même quand la détection passe de 75 % à 0 %. Elle reste telle quelle dans le notebook, et la lecture graine par graine la remplace, en le disant.
- **« Sans connexion TCP » semblait améliorer la détection (95 % ± 3) :** c'est un effet de la règle d'arrêt, aucune de ses graines ne s'arrêtant à l'époque 1. Ce n'est pas un gain réel lié au retrait des colonnes.
- **Le saut du portscan à 99,8 % sans le top 15 ne vient pas des fenêtres** (0,5 % sans elles seules). Sa cause n'est pas identifiée.

### 8.8 Phrases proposées pour le rapport

> Le MLP détecte 91 à 98 % des attaques web inconnues après l'époque 1, mais cette détection disparaît sans les caractéristiques de fenêtre (0,1 à 2,3 %). Comme toutes les attaques d'entraînement ciblent une seule machine et un seul port par minute, ce résultat dépend du scénario du banc d'essai et ne peut pas être généralisé à d'autres réseaux.

> La détection du bot par l'autoencodeur varie fortement selon la graine (48 % ± 34, de 22 % à 94 % sur 5 graines).

### 8.9 Limites

- Les tests ajoutés après coup et le top 15 dépendent de test_inconnu : ce sont des diagnostics.
- 5 graines donnent un ordre de grandeur de la dispersion, pas une mesure précise.
- Le MLP n'a été testé sur 5 graines qu'avec la taille (128, 64).
- Le RF et l'autoencodeur utilisent aussi les fenêtres, mais leur dépendance n'a pas été mesurée.

---

## Étape 9 · 5 novembre 2026 · Le RF et l'autoencodeur dépendent-ils des fenêtres ?

**Pourquoi :** l'étape 8 a montré que la détection web du MLP dépend des 4 colonnes de fenêtre. Bedis a validé la même vérification pour les deux modèles retenus.

**Méthode :** RF (profondeur 20) et autoencodeur (goulot 8), avec et sans les 4 colonnes, sur 5 graines. Le seuil vient du benign de val, et test_inconnu sert seulement à mesurer. Aucun modèle du pipeline ne change.

**Fichiers :** `notebooks/04c_fenetres_rf_ae.ipynb`, `reports/04c_fenetres_rf_ae.png`, `models/04c_resultats.joblib` (non versionné). `fit_rf` accepte maintenant une graine (`supervised.py`).

**Résultats, part détectée sur test_inconnu, moyenne [min ; max] sur 5 graines :**

| Modèle | Classe | Avec fenêtres | Sans fenêtres |
|---|---|---|---|
| RF | ddos | 97,3 % [96,0 ; 98,8] | 16,7 % [2,2 ; 43,5] |
| RF | webattack_bruteforce | 10,7 % [10,1 ; 11,0] | 1,3 % [0,5 ; 1,8] |
| RF | webattack_xss | 11,2 % [10,7 ; 11,3] | 0,3 % [0,0 ; 0,5] |
| Autoencodeur | portscan | 100 % [99,9 ; 100] | 99,0 % [96,0 ; 100] |
| Autoencodeur | ddos | 100 % | 91,2 % [61,9 ; 100] |
| Autoencodeur | bot | 49,3 % [21,6 ; 94,3] | 25,8 % [6,1 ; 99,9] |

**Ce qu'il faut retenir :**
1. **Les principales détections de l'autoencodeur tiennent sans les fenêtres :** le portscan presque entièrement, la DDoS sauf pour une graine. Elles ne reposent donc pas surtout sur le profil trouvé à l'étape 8.
2. **Le nom « dos_hulk » que le RF donne à la DDoS dépend fortement des fenêtres.**
3. **Bot est fragile dans tous les cas.** Même en relançant la même graine 0, on passe de 73,5 % à 80,0 %, pour un rappel sur val presque identique (0,8739 et 0,8737). Le modèle enregistré redonne bien 73,5 %. Sa moyenne de 49,3 % diffère légèrement du 48,0 % de l'étape 8 pour cette raison.
4. **Limite :** ces tests ne disent pas ce que feraient les modèles sur un autre réseau.

---

## Étape 10 · 5 novembre 2026 · Notebook 05 : fusion et incidents

### 10.1 Notions utiles

- **Fusion :** on combine les deux modèles pour chaque flux. Si le RF signale une attaque, on garde son nom ; sinon, si le score de l'autoencodeur dépasse le seuil, le flux est marqué « inconnu » ; sinon, pas d'alerte.
- **Incident :** un groupe d'alertes de la même IP source, séparées par moins de 5 minutes. C'est ce que lira l'analyste, et ce que recevront les agents LLM.
- **Incident sans attaque :** un incident dont tous les flux sont en réalité normaux, donc une fausse alerte pour l'analyste.
- **Incident mixte :** un incident qui contient à la fois des flux d'attaque et des flux normaux.

### 10.2 Décision et fichiers

Bedis a validé **RF + autoencodeur**. Le MLP reste un résultat de comparaison.

- **Créés :** `src/isocrates/ml/fusion.py` et `notebooks/05_fusion_incidents.ipynb`.
- **Figures :** `reports/05_fusion_par_classe.png`, `05_incidents_par_machine.png`. Exemple versionné : `reports/05_exemple_incident.json`.
- **Données (non versionnées) :** `data/processed/incidents/test_connu.json`, `test_inconnu.json`, et à part, `verite_test_connu.json`, `verite_test_inconnu.json`.

Aucun réentraînement ni réglage. **La vraie étiquette n'entre jamais dans un incident :** elle est rangée à part pour l'évaluation, et le code le contrôle.

Chaque incident contient : l'IP source, les heures, le nombre de flux, les étiquettes et les sources, les machines et ports contactés, les scores, les fenêtres maximales et deux explications (SHAP pour le RF, colonnes les plus mal reconstruites pour l'autoencodeur).

### 10.3 Résultats par flux

**test_inconnu :**

| Classe | Flux | Nom d'une attaque connue | « inconnu » | Sans alerte | Part en alerte | RF seul | Autoencodeur seul |
|---|---|---|---|---|---|---|---|
| portscan | 160 106 | 55 | 160 047 | 4 | 100,0 % | 0,03 % | 100,0 % |
| ddos | 95 683 | 93 507 | 2 176 | 0 | 100 % | 97,7 % | 100 % |
| bot | 735 | 0 | 540 | 195 | 73,5 % | 0 % | 73,5 % |
| webattack_bruteforce | 1 360 | 148 | 73 | 1 139 | 16,3 % | 10,9 % | 5,4 % |
| webattack_xss | 661 | 75 | 18 | 568 | 14,1 % | 11,3 % | 2,7 % |
| webattack_sql_injection | 12 | 1 | 0 | 11 | 8,3 % | 8,3 % | 0 % |
| benign | 396 886 | 10 | 6 065 | 390 811 | **1,53 %** | | |

Pour bot, retenir 49 % en moyenne sur 5 graines plutôt que 73,5 %.

**test_connu :** part en alerte de 97,97 à 100 % sur toutes les classes ; fausses alertes 0,99 %. Bon nom : dos_hulk 23 710 sur 23 849, dos_goldeneye 1 009 sur 1 015, dos_slowhttptest 727 sur 730, dos_slowloris **647 sur 852**, ftp_patator 601 sur 601, ssh_patator 420 sur 444, heartbleed 1 sur 2.

### 10.4 Résultats par incident

| | test_connu | test_inconnu |
|---|---|---|
| Flux en alerte | 28 960 | 262 715 |
| Incidents | 239 | **487** |
| Incidents avec attaque | 7 | 13 |
| dont avec aussi du benign | 0 | 12 |
| Incidents sans attaque | 232 | **474** |
| Part sans attaque | 97,1 % | **97,3 %** |

Sur test_inconnu, chaque attaque est présente dans au moins un incident : portscan 5, bot 5 (une par machine source), DDoS 1, bruteforce 1, XSS et sql_injection réunies dans 1.

Sensibilité de l'écart, sur val : 552 incidents à 1 minute, 197 à 5 minutes, 80 à 15 minutes.

### 10.5 Ce qu'il faut retenir

1. **Bonne nouvelle : le volume baisse fortement,** de 262 715 flux à 487 incidents.
2. **Mauvaise nouvelle : 97 % des incidents sont de fausses alertes.** La précision de 97,7 % par flux était trompeuse (voir l'étape 7) : elle vient de quelques très gros incidents d'attaque. **C'est exactement le problème de surcharge d'alertes que le projet veut réduire, et il n'est pas encore réglé par le ML seul.**
3. **Ces fausses alertes ne viennent pas d'une seule machine.** Elles sont réparties sur 32 machines, à 45 incidents au plus. Elles sont petites : environ 11 flux chacune, 179 s en médiane. Une priorisation par taille ou par score semble possible, mais elle devra être réglée sur val.
4. **Nuance sur les attaques web :** seuls 14 à 16 % de leurs flux sont signalés, mais chacune se retrouve dans un incident. Ce résultat corrige en partie la phrase « RF + autoencodeur laisse passer les attaques web » de l'étape 7 : c'est vrai flux par flux, moins au niveau des incidents. Mais ces incidents restent noyés parmi les 474 sans attaque.
5. **L'étiquette du RF peut tromper.** 97,7 % des flux de DDoS sont appelés dos_hulk. Le champ `etiquette_expliquee` peut aussi donner un nom très minoritaire : 8 flux sur 139 586 dans l'exemple enregistré.

### 10.6 Limites à citer dans le rapport

- L'écart de 5 minutes est fixé à l'avance, sans justification forte, et le nombre d'incidents en dépend beaucoup.
- Les explications portent sur un seul flux par incident.
- Les chiffres de bot sont instables.
- Les détections du notebook 05 viennent d'un seul entraînement de chaque modèle.

---

## Étape 11 · 5 novembre 2026 · Notebook 05b : priorisation des incidents

### 11.1 Notions utiles

- **Priorisation :** classer les incidents du plus urgent au moins urgent, pour que l'analyste commence par les plus probables.
- **Rang combiné :** on classe les incidents par nombre de flux, puis par score d'anomalie maximal, et on fait la moyenne des deux rangs. Un incident remonte s'il est gros, très anormal, ou un peu des deux.
- **Budget de lecture :** la part des incidents que l'on lit en premier.
- **Ordre d'arrivée :** la référence, c'est-à-dire ce que ferait un analyste sans priorisation.

### 11.2 Décision et fichiers

Bedis a choisi d'ajouter la priorisation.

- **Créés :** `src/isocrates/ml/priority.py` et `notebooks/05b_priorisation_incidents.ipynb`.
- **Figure :** `reports/05b_classes_vues.png`.
- **Non versionnés :** `data/processed/incidents/test_connu_priorise.json`, `test_inconnu_priorise.json`, `models/priority_choice.joblib`. Les fichiers du notebook 05 ne changent pas.

**Règles fixées avant de mesurer sur les tests :** quatre candidats sans vraie étiquette ni IP source, aucun score basé sur le RF (val ne contient que des attaques qu'il connaît), choix sur val, égalités comptées au rang le plus défavorable. Seuls le score retenu et l'ordre d'arrivée sont mesurés sur les tests.

### 11.3 Choix sur val (197 incidents, dont 7 avec attaque)

| Score | Incidents à lire pour voir toutes les attaques | Rang moyen de première vue | Sans heartbleed : à lire |
|---|---|---:|---:|
| ordre d'arrivée | 193 | 133,4 | non calculé |
| `nb_flux` | 142 | 23,3 | 6 |
| `score_max` | 138 | 53,7 | 138 |
| `score_moyen` | 180 | 75,1 | 180 |
| **`rang_combine` (retenu)** | **75** | 30,4 | 59 |

Budget : 75 / 197 = **38,1 % des incidents**.

### 11.4 Mesure unique sur les tests

| | test_connu : score | test_connu : arrivée | test_inconnu : score | test_inconnu : arrivée |
|---|---:|---:|---:|---:|
| Incidents en tout | 239 | 239 | 487 | 487 |
| Lus avec le budget | 90 | 91 | **185** | 186 |
| Avec attaque lus | **7 sur 7** | 2 sur 7 | **13 sur 13** | 3 sur 13 |
| Sans attaque lus | 83 | 89 | **172** | 183 |
| Classes vues dans le budget | 7 sur 7 | 2 sur 7 | 6 sur 6 | 4 sur 6 |
| À lire pour tout voir | 85 | 142 | 121 | 442 |

Rang du premier incident par attaque sur test_inconnu : portscan 2, bot 4, DDoS 17, XSS et sql_injection 50, bruteforce 121.

### 11.5 Ce qu'il faut retenir

1. **La priorisation fonctionne nettement mieux que l'ordre d'arrivée.** Avec le même budget, on lit les 13 incidents avec attaque de test_inconnu, contre 3.
2. **Elle ne règle pas la surcharge.** On lit 62 % d'incidents en moins (185 au lieu de 487), mais 172 des 185 lus sont sans attaque, soit **93 % de fausses alertes** (97,3 % avant). Les agents devront donc encore écarter beaucoup d'incidents.
3. **Le choix est fragile.** Il repose sur 7 incidents avec attaque, et heartbleed (2 flux) le décide. Sans lui, `nb_flux` suffirait avec 6 incidents, contre 59. On garde quand même le critère annoncé, car il protège les petites attaques.
4. **Les attaques web arrivent tard** (rangs 50 et 121). Un budget très court les perdrait.

### 11.6 Limites à citer dans le rapport

- L'idée de regarder la taille des incidents vient d'une observation faite sur test_inconnu (notebook 05). Le score et le budget sont choisis sur val, mais l'idée n'est pas totalement indépendante des tests.
- Le classement se calcule après coup, sur tous les incidents d'un ensemble. Il n'est pas utilisable tel quel en temps réel.
- Les détections viennent d'un seul entraînement, alors que bot est instable.
- Val ne contient que des attaques connues.
- Les autres scores n'ont volontairement pas été mesurés sur les tests : on ne sait donc pas si `nb_flux` y aurait fait mieux.

---

## Étape 12 · 28 décembre 2026 · Notebook 06, première partie : base de connaissances (RAG)

### 12.1 Notions utiles

- **RAG (recherche augmentée) :** on cherche d'abord des documents utiles, puis on les donne au LLM. Il s'appuie sur de vraies fiches au lieu de répondre de mémoire.
- **MITRE ATT&CK :** catalogue officiel des techniques d'attaque (T1046...) et des mitigations, c'est-à-dire des protections (M1031...). **D3FEND :** catalogue officiel de techniques de défense (D3-ITF...).
- **BM25 :** recherche par mots communs. **Vecteurs :** recherche par le sens. **RRF :** fusion des deux listes par leurs rangs. **Rerank :** un second modèle relit chaque passage avec la question et reclasse.
- **Hit@5 :** part des questions dont une bonne fiche est dans les 5 premières. **MRR :** moyenne de 1 / rang de la première bonne fiche.

### 12.2 Ce qui a été fait

- **Installés (accord de Bedis) :** chromadb 1.5.9, rank-bm25 0.2.2, sentence-transformers 6.3.0 et leurs dépendances. numpy, scikit-learn et torch n'ont pas changé, et le RF et l'autoencodeur se rechargent.
- **Données (non versionnées) :** ATT&CK Enterprise 20.2 (`data/raw/attack/`), D3FEND 1.6.0 (`data/raw/d3fend/`).
- **Créés dans `src/isocrates/rag/` :** `config.py`, `knowledge.py`, `chunk.py`, `bm25_index.py`, `dense_index.py`, `fusion.py`, `reranker.py`, `retriever.py`, `evaluation.py`.
- **Créés :** `notebooks/06_rag_attack.ipynb` (construction et contrôles) et `eval/questions_rag.json` (21 questions).
- **Origine du code :** système B2 de https://github.com/Bedis75/multi-agent-rag (commit c6df79a), avec les mêmes réglages. Ajouts : filtre par type dans les deux index, regroupement par fiche, recherche par identifiant.

### 12.3 Résultats

| Type | Fiches | Passages |
|---|---:|---:|
| technique | 706 | 1 155 |
| mitigation | 44 | 111 |
| d3fend | 241 | 241 |
| **Total** | **991** | **1 507** |

- 30 fiches D3FEND sans définition sont exclues (accord de Bedis).
- 111 techniques n'ont aucune mitigation officielle : les agents devront le dire, pas en inventer.
- 36 passages sur 1 507 dépassent la limite du modèle de vecteurs (256 tokens) : leur fin est ignorée par cet index, mais pas par BM25.
- `get_by_id("T1046")` renvoie Network Service Discovery et ses 3 mitigations : M1042, M1031, M1030.

**Étiquette du RF :** `search` ne peut pas filtrer dessus. Mais même comme simple indice, elle change l'ordre. Pour une question décrivant une inondation, T1498 (la bonne famille) est au rang 2 sans indice, au rang 1 avec `dos_hulk`, et au rang 3 avec un faux indice `ftp_patator`. C'est un seul exemple, pas une mesure.

### 12.4 Limites

- Les questions et réponses attendues sont rédigées par Claude à partir des fiches officielles, sans utiliser le moteur de recherche. Bedis les a validées avant toute mesure (voir 12.5).
- Avec 21 questions, une seule réponse change le Hit@5 d'environ 5 points.
- Les questions doivent être posées en anglais, langue des fiches et des modèles.

### 12.5 Validation des questions, avant la mesure

- **Corrections de Bedis :** Q01 n'accepte plus que T1046 ; Q14 n'accepte plus que M1030 et M1035. Les 19 autres sont inchangées.
- **Mots communs entre chaque question et les titres attendus :** au plus un mot par titre. Q17 et Q18 : aucun. Q20 : « database », 1 mot sur 4. Q04 (« password ») et Q21 (« account ») : 1 mot sur 2. Aucune reformulation nécessaire.
- **Fichier figé et committé avant la mesure**, avec les étiquettes du test complémentaire sur le RF.

---

## Étape 13 · 28 décembre 2026 · Notebook 06, seconde partie : mesure de la recherche

**Conditions :** 21 questions figées dans le commit `4ace2bb` avant la mesure (le notebook vérifie que le fichier n'a pas changé). Filtre par type partout. Aucun réglage changé ensuite. Mesure principale sans l'étiquette du RF.

### 13.1 Résultats

| Méthode | Hit@1 | Hit@5 | MRR |
|---|---:|---:|---:|
| BM25 | 3 sur 21 | 7 sur 21 | 0,212 |
| **Vecteurs** | **7 sur 21** | **12 sur 21** | **0,465** |
| Hybride + rerank | 5 sur 21 | 11 sur 21 | 0,340 |

Par type (Hit@1 · Hit@5 · MRR, sur 7 questions) :

| Type | BM25 | Vecteurs | Hybride + rerank |
|---|---|---|---|
| technique | 1 · 2 · 0,206 | 2 · 3 · 0,378 | 1 · 2 · 0,229 |
| mitigation | 2 · 4 · 0,357 | 2 · 5 · 0,500 | **4 · 7 · 0,664** |
| d3fend | 0 · 1 · 0,071 | **3 · 4 · 0,518** | 0 · 2 · 0,126 |

**Questions ratées en Hit@5 :**
- hybride (10) : Q01, Q03, Q05, Q06, Q07, Q15, Q16, Q17, Q18, Q19 ;
- vecteurs (9) : Q01, Q05, Q06, Q07, Q08, Q13, Q16, Q18, Q19.

Le détail de ce qui a été trouvé à la place est dans le notebook. Exemple : pour Q01 (portscan), les trois méthodes placent T1205.001 Port Knocking en premier au lieu de T1046.

**Complément, étiquette du RF (rang de la bonne fiche, hybride) :**

| Question | Sans | Bonne étiquette | Fausse étiquette |
|---|---|---|---|
| Q02 (DDoS) | 1 | 1 (dos_hulk) | 1 (ftp_patator) |
| Q03 (slowloris) | 10 | 7 (dos_slowloris) | absente des 10 (ssh_patator) |
| Q04 (SSH) | 2 | 2 (ssh_patator) | 1 (dos_hulk) |
| Q06 (heartbleed) | absente | absente (heartbleed) | absente (dos_goldeneye) |

### 13.2 Ce qu'il faut retenir

1. **L'hybride + rerank n'est pas le meilleur au total.** Les vecteurs seuls font légèrement mieux, mais une seule question les sépare en Hit@5 : ce n'est pas assez pour conclure.
2. **Selon le type, le classement change :** l'hybride est le meilleur sur les mitigations (7 sur 7), les vecteurs sur D3FEND (4 sur 7).
3. **Les techniques sont mal trouvées par toutes les méthodes** (au mieux 3 sur 7).
4. **Le rerank enterre de bonnes fiches :** la bonne fiche est parmi les candidats pour 19 questions sur 21, mais seulement 11 finissent dans les 5 premières.
5. **Ce n'est pas un bug :** le classement est identique à celui du code B2 d'origine sur les 21 questions.
6. **L'étiquette du RF : aucune conclusion** avec 4 questions.
7. L'hybride reste la méthode par défaut : changer maintenant serait choisir sur les questions de test.

### 13.3 Rapport

Le dépôt B2 est cité dans `references.bib` (clé `multiagentrag`) et dans le chapitre 1. Le PDF n'est pas recompilé, car LaTeX n'est pas installé dans WSL.

---

## Étape 14 · 28 décembre 2026 · Préparation du choix de la méthode de l'agent ATT&CK

**Aucune recherche ni aucun appel à l'API n'a été fait sur les nouvelles questions.** Les résultats de l'étape 13 ne changent pas.

- **Jeux de questions :** les 21 questions de `eval/questions_rag.json` deviennent le jeu de **réglage**. `eval/questions_test_agents.json` contient 20 nouvelles questions de **test**, Techniques seulement, dont 4 où la réponse attendue est « incertain ». Elles attendent la validation de Bedis.
- **Origine :** rédigées par Claude à partir des fiches officielles, sans utiliser le moteur de recherche. Aucune ne partage plus d'un mot avec un titre attendu.
- **Git :** `.env` était déjà ignoré ; `cache/` ne l'était pas et a été ajouté à `.gitignore`.
- **Liens D3FEND → ATT&CK :** un fichier officiel existe pour la version 1.6.0 (0,6 Mo à télécharger, 14,8 Mo sur le disque). Pas encore téléchargé. Un essai sur 9 techniques montre deux limites : T1046 n'a aucun lien, et T1498 et T1499 ont exactement les 11 mêmes défenses. Ces liens sont déduits des objets communs (par exemple « mot de passe »), donc moins précis que les mitigations officielles.

**Méthodes à comparer (choix de Bedis), modèle claude-haiku-5-5 :**
- A : LLM seul, sans RAG ;
- B : hybride + rerank, 5 fiches, puis choix du LLM ;
- C : reformulation par le LLM, fusion BM25 + vecteurs sans rerank, 20 fiches (nom et courte description), puis choix du LLM.

**Règle de choix, fixée avant la mesure :** on garde la méthode qui a le plus de bonnes réponses sur les 20 questions de test. Si l'écart est de 2 questions ou moins, c'est une égalité et on garde C, car ses réponses s'appuient sur des fiches vérifiables. « Incertain » est compté à part ; c'est une bonne réponse seulement quand c'est la réponse attendue. Une seule mesure sur le test.

---

## Étape 15 · 28 décembre 2026 · Début du notebook 07 : choix de la méthode de l'agent ATT&CK

### 15.1 Ce qui a été fait

- **Questions de test validées par Bedis** (T05 accepte aussi T1110.004, T13 dit « FTP » au lieu de « port 21 », T16 accepte aussi T1078) et figées dans le commit `841f6a2`. T17 n'accepte que T1095.
- **Installé :** anthropic 2.25.0. numpy, scikit-learn et torch n'ont pas changé.
- **Créés dans `src/isocrates/agents/` :** `config.py` (modèle, prix, budget), `llm.py` (appels, cache, suivi du budget), `attack_choice.py` (méthodes A, B, C et jugement des réponses).
- **Créés :** `notebooks/07_agents.ipynb` et `eval/depenses_llm.json` (total dépensé, mis à jour après chaque appel).
- **Modifiés :** `retriever.py` (fonction `search_without_rerank`), `knowledge.py` et `rag/config.py` (liens D3FEND).
- **Clé API :** lue dans `.env` par python-dotenv, jamais affichée ni enregistrée. `.env` et `cache/` sont ignorés par Git.
- **Liens D3FEND :** 349 techniques sur 706 ont au moins une défense liée. T1046 (portscan) n'en a aucune. Contrôle : mêmes défenses que le site officiel pour T1046, T1110, T1498 et T1499.

### 15.2 Déroulement

1. Règle de choix écrite dans le notebook.
2. Réglage sur les 7 questions Techniques du notebook 06 : 7 sur 7 pour A, B et C dès la première version des consignes, donc aucun ajustement.
3. Consignes et code d'analyse figés dans le commit `ba36912`, puis **une seule mesure** sur les 20 questions.

### 15.3 Résultats

| | A : LLM seul | B : hybride + rerank, 5 fiches | C : reformulation, 20 fiches |
|---|---:|---:|---:|
| **Bonnes réponses** | **20 sur 20** | **20 sur 20** | **20 sur 20** |
| Erreurs | 0 | 0 | 0 |
| « Incertain » à tort | 0 | 0 | 0 |
| Avec technique (16) | 16 | 16 | 16 |
| Cas « incertain » (4) | 4 | 4 | 4 |
| Exactes / parente seulement | 19 / 1 | 19 / 1 | 20 / 0 |
| ID inventés | 0 | 0 | 0 |
| Bonne fiche donnée au LLM (sur 16) | sans objet | 9 | **16** |
| Réponses hors des fiches données (sur 16) | sans objet | 8 | **0** |
| Tokens entrée / sortie | 8 441 / 3 382 | 34 856 / 3 719 | 54 205 / 4 690 |
| Coût | 0,0025 $ | 0,0054 $ | 0,0078 $ |
| Durée par question | 1,3 s | 1,4 s | 2,3 s |

Aucune question ratée. Total dépensé pour le projet : **0,021 $ sur 10 $**.

### 15.4 Ce qu'il faut retenir

1. **Le test est trop facile : il ne départage pas les méthodes.** Il ne prouve pas que le RAG améliore les réponses.
2. **C est retenue par la règle d'égalité,** parce que ses réponses sont vérifiables : la bonne fiche est toujours donnée au LLM, et sa réponse est toujours parmi ces fiches.
3. **La recherche de C dépend du savoir du LLM,** qui reformule avec le bon vocabulaire. Dans 6 cas sur 16, il écrit même le nom exact d'une technique attendue.
4. Un contrôle séparé confirme que les réponses attendues n'ont pas été envoyées au LLM.

### 15.5 Limites

- 20 questions seulement : un petit écart ne prouve rien.
- Questions écrites par un modèle Claude et réponses d'un modèle Claude : cela peut avantager A.
- Les questions sont des descriptions claires, et les cas « incertain » contiennent souvent un indice (« No other information »). Les vrais incidents sont des JSON bruts, avec 93 % de fausses alertes parmi ceux à lire.

---

## Étape 16 · 28 décembre 2026 · Notebook 07b : agent Enquêteur (réglage sur val)

### 16.1 Notions utiles

- **Agent :** un LLM qui peut appeler des fonctions Python (des outils), lire leurs résultats, puis conclure.
- **LangGraph :** bibliothèque qui décrit l'agent comme un graphe. Ici : LLM → outils → LLM → ... → fin, en 6 tours au maximum.
- **Masquage :** remplacer les vraies IP par machine_A, machine_B..., et les dates par un temps depuis le début de l'incident. Le LLM ne peut ainsi pas reconnaître le jeu de données.

### 16.2 Ce qui a été fait

- **Installé :** langgraph 1.3.6 (9,3 Mo avec ses dépendances). numpy, scikit-learn et torch n'ont pas changé.
- **Créés dans `src/isocrates/agents/` :** `masking.py`, `prepare.py`, `tools.py` (get_incident, compare_to_normal, get_flows), `investigator.py`. `llm.py` a une fonction de plus pour les appels avec outils.
- **Créés :** `notebooks/07b_enqueteur.ipynb`, `reports/07b_exemples_enqueteur.md` (3 enquêtes complètes), `eval/incidents_test_enqueteur.json` (50 incidents de test, **pas encore lancés**).
- **Piège évité :** les numéros d'incident suivent l'ordre des IP, et presque toutes les attaques de val ont un numéro entre 0001 et 0011. Le LLM reçoit donc de nouveaux numéros tirés au sort.
- **Référence du trafic normal :** benign de train seulement (699 151 flux et 1 091 fausses alertes).
- **Sécurité :** un chiffre cité mais absent des données transforme la décision en « incertain ».

### 16.3 Résultats sur 20 incidents de val (7 avec attaque, 13 sans)

| | Toujours « fausse alerte » | Étiquette du RF seule | a) LLM sans outils | b) Enquêteur |
|---|---:|---:|---:|---:|
| Attaques reconnues | 0 | 7 | 6 | 6 |
| Attaques « incertain » | 0 | 0 | 1 | 1 |
| **Attaques perdues** | **7** | **0** | **0** | **0** |
| Fausses alertes écartées | 13 | 13 | 10 | 2 |
| Fausses alertes « incertain » | 0 | 0 | 3 | 9 |
| Fausses alertes prises pour une attaque | 0 | 0 | 0 | 2 |
| Coût | 0 $ | 0 $ | 0,011 $ | 0,032 $ |

Trois versions de la consigne et des outils ont été essayées, toutes sur ces 20 incidents. La troisième est gardée. Le détail est dans le notebook.

**Contrôle ajouté : les 7 attaques avec l'étiquette du RF remplacée par « inconnu »**

| | a) sans outils | b) Enquêteur |
|---|---:|---:|
| Attaques reconnues | 3 | 6 |
| Attaques « incertain » | 3 | 1 |
| **Attaques perdues** | **1 (heartbleed)** | **0** |

### 16.4 Ce qu'il faut retenir

1. **Avec l'aide du RF, la version sans outils fait mieux** : elle écarte plus de fausses alertes, pour moins cher.
2. **Sans l'aide du RF, elle perd une attaque et l'Enquêteur n'en perd aucune.** C'est la situation de test_inconnu.
3. **L'Enquêteur écarte trop peu de fausses alertes** (2 sur 13).
4. Val ne montre pas l'utilité du LLM : l'étiquette du RF seule y a tout juste, car le RF connaît ces attaques.
5. L'Enquêteur appelle toujours les 3 outils d'un coup, puis conclut : 2 tours sur 6 possibles.

### 16.5 Limites

- 20 incidents, et des consignes réglées sur ces mêmes incidents : scores optimistes.
- Une seule réponse par incident, alors qu'un LLM peut varier d'un appel à l'autre.
- Le contrôle vérifie qu'un chiffre existe, pas qu'il est bien interprété.
- « interne » veut dire « adresse privée », ce qui inclut la machine de l'attaquant du banc d'essai.

### 16.6 Les 50 incidents de test_inconnu (préparés, pas lancés)

13 avec attaque et 37 sans attaque tirés au sort (graine 42) : 20 dans le budget de lecture et 17 hors budget. Les deux groupes seront à lire séparément, car ce mélange ne respecte pas les proportions réelles (172 et 302).

### 16.7 À respecter pour l'agent Réponse

T1046 (portscan) n'a aucune défense D3FEND officielle. L'agent devra le dire et donner les mitigations ATT&CK (M1042, M1031, M1030), sans rien inventer.

Total dépensé pour le projet : **0,152 $ sur 10 $**.

---

## Étape 17 · 28 décembre 2026 · Notebook 07c : Enquêteur version 4, mesure sur val

### 17.1 Ce qui a été fait

- **Créés :** `src/isocrates/agents/investigator_v4.py`, `notebooks/07c_enqueteur_v4.ipynb`, `reports/07c_exemples_enqueteur_v4.md` (2 enquêtes complètes). `llm.py` accepte un seul outil par tour et garde la raison d'un refus de l'API.
- **Inchangés :** la v3, ses résultats, le masquage, la règle interne / externe, et la version a) sans outils.
- **Nouveautés de v4 :** elle part du résumé, choisit un seul outil à la fois, s'arrête dès qu'elle a assez de preuves, demande au moins 2 preuves pour « attaque », et n'accepte plus le simple manque d'historique comme raison de répondre « incertain ».
- **Écart avec la demande :** faire écrire au modèle son hypothèse à chaque tour a été bloqué par l'API dans 13 essais sur 16 (catégorie `reasoning_extraction`). On garde à la place le résumé de réflexion que l'API fournit officiellement. Ces essais ont été faits sur des incidents déjà vus.

### 17.2 D'où vient la « médiane des fausses alertes »

Elle vient des 1 091 fausses alertes levées sur le trafic normal de **train** (lundi à mercredi). Contrôle : aucun de ces flux n'est dans val, test_connu ou test_inconnu.

### 17.3 Règle de choix, écrite avant la mesure

Avec l'étiquette du RF cachée, on garde la version qui perd le moins d'attaques. À égalité, celle qui écarte le plus de fausses alertes. Pas de v5.

### 17.4 Résultats (7 attaques, 40 nouveaux incidents sans attaque)

| | a) étiquette visible | b) v4, étiquette visible | a) étiquette cachée | b) v4, étiquette cachée | RF seul (visible) |
|---|---:|---:|---:|---:|---:|
| Attaques reconnues | 5 | 3 | 2 | 4 | 7 |
| Attaques « incertain » | 2 | 4 | 4 | 3 | 0 |
| **Attaques perdues** | 0 | 0 | **1** | **0** | 0 |
| Fausses alertes écartées (sur 40) | 26 | 28 | 26 | **28** | 40 |
| Fausses alertes « incertain » | 12 | 11 | 12 | 11 | 0 |
| Fausses alertes prises pour une attaque | 2 | 1 | 2 | 1 | 0 |
| Outils appelés en moyenne | 0 | 1,17 | 0 | 1,17 | 0 |
| Coût (47 incidents) | 0,027 $ | 0,071 $ | 0,027 $ | 0,071 $ | 0 $ |

« Toujours fausse alerte » écarte 40 fausses alertes sur 40, mais perd les 7 attaques.

**Version retenue : l'Enquêteur v4.**

### 17.5 Ce qu'il faut retenir

1. **Le choix tient à une seule attaque, heartbleed.** Sans outils, on ne voit que 2 flux. Avec `get_flows`, l'agent voit une réponse de 7 818 181 octets pour 15 066 envoyés.
2. **Aucune attaque perdue ne veut pas dire toutes reconnues :** 3 sur 7 restent « incertain » et vont à l'analyste.
3. **v4 écarte 28 fausses alertes sur 40.** Il en reste 12 pour l'analyste.
4. **Sur val, le RF seul est parfait,** car il connaît ces attaques. Le test final dira ce qu'il vaut sur des attaques inconnues.
5. **Le contrôle des chiffres a un défaut :** il a pris « flux 2 » pour un chiffre à vérifier. Une fausse alerte est donc devenue « incertain ». Rien n'est corrigé après la mesure.

### 17.6 Limites

- Les consignes de a) et de b) citent parmi les signes d'attaque une réponse très grosse à une petite demande, ce qui décrit justement heartbleed. Ce signe a été ajouté pendant le réglage, en connaissant les attaques de val : le succès sur heartbleed est donc en partie préparé. Seule b) peut voir ces octets, grâce à ses outils.
- Les 7 attaques avaient déjà servi au réglage ; seuls les 40 incidents sans attaque sont nouveaux.
- Une seule réponse par incident, et le LLM varie : la version a), inchangée, reconnaît 5 attaques ici contre 6 à l'étape 16.
- L'écart entre a) et b) vient des outils et de la consigne, qui diffèrent toutes les deux.

Total dépensé pour le projet : **0,286 $ sur 10 $**.

---

## Étape 18 · 28 décembre 2026 · Notebook 07d : préparation du test final de l'Enquêteur

**Rien n'est lancé.** Aucun appel au LLM n'a été fait sur les 50 incidents de test. La mesure attend l'accord de Bedis.

- **Créé :** `notebooks/07d_test_final_enqueteur.ipynb`. Les vérifications sont exécutées. Les cellules de mesure et de résultats sont écrites mais pas exécutées : la variable `MESURE_AUTORISEE = False` les bloque.
- **Inchangés :** v4, la version a), les consignes et les outils.
- **Règles écrites avant la mesure :** la mesure principale garde l'étiquette du RF visible (RF seul, a) sans outils, b) v4). La mesure secondaire la cache, pour a) et b). « Perdue » = attaque classée « fausse_alerte ». Un refus de l'API reste « incertain », sans relance, et il est compté à part. Une seule mesure, aucun réglage après.

| Vérification (sans LLM) | Résultat |
|---|---|
| Les 50 incidents reconstruits sont ceux de la liste figée | oui : même IP source, même nombre de flux (258 020 au total), même vérité |
| Nouveaux numéros tirés au sort (graine 2026) | `incident_01` à `incident_50` |
| Masquage du résumé et des outils, avec les vraies IP | 1 200 textes contrôlés, 0 fuite |
| Dépenses du projet | inchangées : 0,285576 $, 491 appels |

- **Essai à blanc :** les cellules de mesure et de résultats ont été essayées hors du notebook avec un faux LLM local (réponses inventées, étiquette du RF neutralisée, réseau bloqué). Elles fonctionnent. Aucun de ces chiffres n'est un résultat.
- **Coût estimé :** 0,38 $ pour 400 appels. Cas extrême : 0,665 $ pour 700 appels, au-dessus de la limite de 0,50 $ qui demande l'accord de Bedis.
- **Limites :** 13 attaques seulement (5 portscan, 5 bot, 2 web, 1 ddos), et une seule réponse du LLM par incident.

---

## Étape 19 · 28 décembre 2026 · Notebook 07d : test final de l'Enquêteur

### 19.1 Ce qui a été fait

- **Accord de Bedis :** « OK for the final test, max $0.67 », après le commit de la préparation (15e3121).
- **Une seule mesure,** sans coupure ni erreur, sur 50 incidents de jeudi et vendredi : 13 avec attaque, 37 sans. Le Random Forest (RF) n'a jamais appris ces attaques.
- **Modifiés :** `notebooks/07d_test_final_enqueteur.ipynb` (exécuté), `eval/depenses_llm.json`. **Inchangés :** v4, a), les consignes, les outils et les règles.
- `MESURE_AUTORISEE` reste à `True` dans le notebook, car les sorties viennent de cette exécution. La mesure est faite et ne doit pas être refaite.

### 19.2 Explication simple pour la professeure

Le détecteur produit beaucoup d'alertes, presque toutes fausses. On compare trois façons de les trier :
- **RF seul :** on croit l'étiquette du Random Forest. Si elle dit « inconnu », on écarte l'alerte.
- **a) LLM sans outils :** le LLM lit un résumé de l'incident et décide.
- **b) Enquêteur v4 :** le LLM peut aussi demander les flux, ou une comparaison avec le trafic normal, avant de décider.

Le LLM a trois réponses : « attaque », « fausse alerte », ou « incertain », qui envoie l'incident à un humain. L'erreur grave est d'écarter une vraie attaque : on dit qu'elle est **perdue**.

**Résultat :** le RF seul perd 10 attaques sur 13. Le LLM n'en perd aucune, avec ou sans outils. En échange, il laisse à l'humain une grande partie des fausses alertes.

### 19.3 Attaques

« Visible » : le LLM voit l'étiquette du RF (mesure principale). « Cachée » : elle est remplacée par « inconnu » (mesure secondaire).

| Type | Résultat | RF seul | a) visible | b) visible | a) cachée | b) cachée |
|---|---|---:|---:|---:|---:|---:|
| **Total (13)** | reconnues | 3 | 5 | 8 | 6 | 8 |
| | incertaines | 0 | 8 | 5 | 7 | 5 |
| | **perdues** | **10** | **0** | **0** | **0** | **0** |
| portscan (5) | reconnues | 0 | 3 | 4 | 4 | 5 |
| | incertaines | 0 | 2 | 1 | 1 | 0 |
| | perdues | 5 | 0 | 0 | 0 | 0 |
| ddos (1) | reconnues | 1 | 1 | 1 | 1 | 0 |
| | incertaines | 0 | 0 | 0 | 0 | 1 |
| | perdues | 0 | 0 | 0 | 0 | 0 |
| bot (5) | reconnues | 0 | 1 | 3 | 1 | 3 |
| | incertaines | 0 | 4 | 2 | 4 | 2 |
| | perdues | 5 | 0 | 0 | 0 | 0 |
| web (2) | reconnues | 2 | 0 | 0 | 0 | 0 |
| | incertaines | 0 | 2 | 2 | 2 | 2 |
| | perdues | 0 | 0 | 0 | 0 | 0 |

### 19.4 Fausses alertes

| Groupe | Résultat | RF seul | a) visible | b) visible | a) cachée | b) cachée |
|---|---|---:|---:|---:|---:|---:|
| dans le budget (20) | écartées | 20 | 4 | 6 | 4 | 6 |
| | incertaines | 0 | 13 | 12 | 13 | 12 |
| | prises pour une attaque | 0 | 3 | 2 | 3 | 2 |
| hors budget (17) | écartées | 17 | 11 | 12 | 11 | 12 |
| | incertaines | 0 | 6 | 4 | 6 | 4 |
| | prises pour une attaque | 0 | 0 | 1 | 0 | 1 |

### 19.5 Refus, contrôles et coût

| | a) visible | b) visible | a) cachée | b) cachée |
|---|---:|---:|---:|---:|
| Refus de l'API | 0 | 0 | 0 | 0 |
| Incidents avec un chiffre non vérifié | 2 | 6 | 2 | 7 |
| `compare_to_normal` appelé | 0 | 36 | 0 | 35 |
| `get_flows` appelé | 0 | 26 | 0 | 29 |
| Outils par incident (moyenne) | 0 | 1,24 | 0 | 1,28 |
| Coût si la version était lancée seule | 0,031 $ | 0,090 $ | 0,031 $ | 0,092 $ |

**Coût réel : 0,1334 $** pour 180 appels, car le cache évite de payer deux fois une demande identique.

### 19.6 Pourquoi le LLM s'est trompé

Aucune attaque perdue. Voici les fausses alertes prises pour une attaque, les mêmes dans les deux modes :

| Incident | Version | Ce que le LLM a cru voir | Ce qu'on peut en dire |
|---|---|---|---|
| incident_15 | a) | balayage : 92 machines et 577 connexions dans la minute la plus chargée, ports 22 et 445 | ce maximum compte tout le trafic de la machine ; l'incident n'a que 18 flux vers 9 machines |
| incident_28 | a) et b) | balayage : 238 machines, 1 741 connexions, 36 % de RST | même confusion ; l'incident n'a que 53 flux vers 35 machines, presque tous sur les ports web 443 et 80 |
| incident_35 | a) | balayage : 127 machines, 844 connexions, 67 % de RST, port 445 | même confusion ; l'incident n'a que 38 flux vers 22 machines |
| incident_06 | b) | contacts réguliers vers une machine extérieure : 3 flux de 120 s | 120 s est la durée maximale d'un flux dans LYCOS : c'est probablement une seule longue connexion web coupée en 3 |
| incident_31 | b) | envoi vers une machine « externe » sans réponse, et tentatives sur les ports 8610 et 8612 | l'adresse « externe » est 224.0.0.251 (mDNS, annonces du réseau local), et l'autre est l'adresse de diffusion du réseau : personne ne répond, c'est normal |

Aucun réglage n'est tiré de ces erreurs.

### 19.7 Ce qu'il faut retenir

1. **Le LLM est utile là où le RF est aveugle :** aucune attaque perdue, contre 10 pour le RF seul.
2. **v4 fait un peu mieux que a)** (8 attaques reconnues contre 5, 18 fausses alertes écartées contre 15), pour environ 3 fois le prix.
3. **L'avantage de v4 sur les attaques perdues, vu sur val, n'est pas confirmé :** ici, a) n'en perd pas non plus.
4. **Le tri reste modeste :** dans le budget, 14 fausses alertes sur 20 restent à lire avec v4.
5. **Les deux versions écartent moins de fausses alertes que sur val :** 49 % contre 70 % pour v4, 41 % contre 65 % pour a). Les incidents ne sont pas choisis de la même façon, donc la comparaison est approximative.
6. **Les attaques web restent « incertain » :** les données ne montrent pas le contenu des requêtes.

### 19.8 Limites

- 13 attaques seulement, dont 1 ddos et 2 web : les écarts entre v4 et a) ne sont pas une preuve solide.
- Dans ces 50 incidents, le RF ne nomme une attaque que pour de vraies attaques. Son étiquette est donc un très bon indice ici, même si le nom est faux (« dos_hulk » pour le ddos et les 2 web).
- La mesure cachée dépend de la visible : 44 résumés sur 50 sont identiques. Seuls 6 incidents changent, tous avec attaque.
- Une seule réponse par incident, alors que le LLM varie.
- Les 50 incidents ne respectent pas les proportions réelles : on ne peut pas en tirer un taux pour tout test_inconnu.
- Le contrôle des chiffres a transformé une attaque reconnue en « incertain » dans chaque mode, dont une à tort (incident_20, étiquette cachée).

Total dépensé pour le projet : **0,419 $ sur 10 $**.

---

## Étape 20 · 28 décembre 2026 · Notebook 07e : les 3 derniers agents et le graphe complet

### 20.1 Ce qui a été fait

- **Créés dans `src/isocrates/agents/` :** `attack_agent.py` (technique ATT&CK), `response_agent.py` (actions proposées), `report_agent.py` (rapport), `soc_graph.py` (graphe complet et fonction `run_soc`), `json_call.py` (appel au LLM avec réponse JSON).
- **Créés :** `notebooks/07e_graphe_complet.ipynb`, `eval/techniques_attendues_val.json` (écrit avant tout appel, **pas encore validé par Bedis**), `reports/07e_exemples_rapports.md` (3 rapports, IP masquées).
- **Inchangés :** l'Enquêteur v4, la version a), leurs consignes, leurs outils, la méthode C et les notebooks déjà faits.
- **Seulement sur val :** aucun appel sur test_connu ni test_inconnu, aucun choix tiré du notebook 07d. Une seule version des consignes, aucun réglage après la mesure.

### 20.2 Comment ça marche

1. **Enquêteur v4 :** attaque, incertain ou fausse alerte. Une fausse alerte va directement au rapport court.
2. **Agent ATT&CK :** cherche la technique avec la méthode C. Le code vérifie que l'identifiant (ID) existe.
3. **Agent Réponse :** le code prend la liste officielle des actions pour cette technique, le LLM en choisit 3 au maximum, le code vérifie chaque ID. Technique incertaine : seulement des vérifications à faire.
4. **Agent Rapport :** le code remplit un format imposé (Pydantic, une bibliothèque qui refuse un champ absent ou faux). Le LLM écrit seulement le résumé. Les vraies IP sont remises à la fin, sur l'ordinateur.
5. **Humain :** le rapport reste « en attente ». Chaque action est « proposée », rien n'est exécuté.

### 20.3 Résultats sur les 47 incidents de val (7 avec attaque, 40 sans)

| Technique trouvée pour les 7 attaques | exactes | parentes | « incertain » | fausses |
|---|---:|---:|---:|---:|
| étiquette du RF visible (mesure demandée) | 6 | 0 | 1 (heartbleed) | 0 |
| étiquette cachée (contrôle ajouté) | 3 | 0 | 3 | 1 (ssh_patator) |

| Autres contrôles | Résultat |
|---|---|
| Fausses alertes écartées par l'Enquêteur (rapport court) | 28 sur 40 |
| Fausses alertes restantes : technique « incertain » (bonne réponse) | 5 sur 12 |
| **Fausses alertes restantes : technique nommée à tort** | **7 sur 12** |
| ID inventés, ou actions hors de la liste officielle | 0 |
| Actions pour les attaques : adaptées / discutables / sans rapport | 13 / 3 / 0 (jugement de Claude, à relire) |
| Rapports avec un chiffre non vérifié | 4 sur 47 |
| Pannes ou refus réels de l'API | 0 |
| Pannes simulées où l'incident arrive à l'analyste | 18 sur 18 |
| Coût et durée d'un incident complet, Enquêteur compris | 0,0038 $, 25 s |
| Coût et durée d'une fausse alerte | 0,0018 $, 12 s |

**Coût de l'étape : 0,0552 $** pour 118 appels (limite : 0,30 $). Total du projet : **0,474 $ sur 10 $**.

### 20.4 Problèmes trouvés

1. **L'agent ATT&CK dépend beaucoup de l'étiquette du RF :** 6 techniques justes avec elle, 3 sans elle. Sur une attaque inconnue du RF, il faut attendre le second résultat.
2. **Il nomme trop souvent une technique sur une fausse alerte** (7 sur 12, surtout T1071.001, le trafic web).
3. **L'agent Réponse propose alors de filtrer du trafic normal** dans 6 de ces 7 cas. Correction possible : quand l'Enquêteur est « incertain », le code n'autorise que des vérifications et des actions d'observation.
4. **Heartbleed :** aucune vérification ne propose de contrôler la version d'OpenSSL, alors que le RF nomme heartbleed. Correction possible : demander une vérification qui teste l'attaque nommée par le RF.
5. **Certaines actions conviennent mal,** comme la double authentification sur FTP. Pour dos_goldeneye, les 3 actions observent l'attaque sans la freiner.

Aucune correction n'est faite : ce serait une nouvelle version, à mesurer de nouveau sur val.

### 20.5 Limites

- 7 attaques seulement, connues du RF et déjà vues pendant le réglage de l'Enquêteur.
- Une seule réponse par incident, alors que le LLM varie.
- Un ID officiel n'est pas toujours la meilleure action.

### 20.6 Une comparaison plus juste pour le test final (07d)

Calculée avec les résultats existants, sans nouvel appel. « À lire » : tout ce qui n'est pas classé « fausse_alerte ».

| Sur les 50 incidents de 07d | À lire | Attaques perdues | À lire, si on garde seulement le budget de l'étape 11 |
|---|---:|---:|---:|
| ML complet, sans LLM | 50 | 0 | 33 |
| a) LLM sans outils | 35 | 0 | 29 |
| v4 | 32 | 0 | 27 |

- **« Le RF seul perd 10 attaques » ne veut pas dire que le pipeline ML les perd.** Le RF ne sait pas les nommer, mais l'autoencodeur les signale : les 13 attaques sont bien dans les alertes. « RF seul » est une référence où l'on jetterait toute alerte « inconnu », ce que le pipeline ne fait pas.
- **L'apport réel du LLM est donc de réduire la lecture :** 18 incidents de moins avec v4 (50 → 32), sans perdre d'attaque. Il ne « sauve » pas 10 attaques.
- **Le tri sans LLM de l'étape 11 fait déjà une grande partie du travail.** Il garde les 13 attaques et 20 fausses alertes, donc 33 incidents. Avec v4 en plus, il en reste 27 : le gain du LLM est alors de 6 incidents.
- Ces 50 incidents ne respectent pas les proportions réelles : ces nombres ne se transposent pas à tout test_inconnu.

### 20.7 Améliorations futures

Ces corrections viennent en partie d'erreurs vues sur le test : les mesurer demanderait de **nouvelles données de test**.

- **Contrôle des chiffres trop strict :** il refuse un numéro d'ordre (« flux 2 »), le nombre de flux lus ou une conversion juste (4.3 Mo).
- **Minute la plus chargée prise pour un balayage :** ce maximum compte tout le trafic de la machine, pas seulement l'incident. Le séparer clairement dans le résumé.
- **Adresses de diffusion dites « externes » :** 224.0.0.251 (annonces mDNS du réseau local) devrait être « diffusion », pas « externe ».
- **Flux longs coupés à 120 s :** une seule longue connexion devient plusieurs flux et ressemble à des contacts réguliers. Recoller ces morceaux avant l'enquête.

---

## Étape 21 · 28 décembre 2026 · Notebook 07f : trois corrections de l'agent Réponse

### 21.1 Ce qui a été fait

- **Techniques attendues validées par Bedis :** `"valide_par_bedis": true` dans `eval/techniques_attendues_val.json`, rien d'autre n'est changé.
- **Créés :** `src/isocrates/agents/response_agent_v2.py` (les trois règles), `notebooks/07f_reponse_v2.ipynb`, `eval/regles_reponse_v2.json` (règles et critères, écrits avant tout appel), `eval/incidents_val_nouveaux.json` (20 incidents, écrits avant tout appel), `reports/07f_exemples_rapports.md` (3 rapports, IP masquées).
- **Modifié :** `soc_graph.py`. `run_soc(incident_id, "v2")` choisit la nouvelle version ; sans rien préciser, c'est toujours l'ancienne. Le notebook 07e a été rejoué dans un dossier temporaire : mêmes résultats (seuls la ligne « Validé par Bedis » et les totaux de dépense changent).
- **Inchangés :** l'Enquêteur v4, la version a), leurs consignes, leurs outils, la méthode C.
- **Seulement sur val.** Aucun choix tiré de 07d. Une seule version des consignes, une seule mesure, aucun réglage après.

### 21.2 Les trois règles, écrites dans le code

- **A. Enquêteur « incertain » :** seulement des vérifications et des actions qui observent. Le code retire le reste, même un « bloquer » caché dans une phrase.
- **B. Enquêteur « attaque », technique connue :** au moins une action qui freine. Si le LLM n'en choisit pas, le code en ajoute une et le dit. Si la liste officielle n'en a pas, le rapport le dit.
- **C. Le RF nomme une attaque :** une vérification écrite à l'avance teste cette attaque (heartbleed : la version d'OpenSSL). Elle s'ajoute aux 3 actions et reste une « piste du RF, non confirmée ».

**Comment savoir si une action observe ou freine ?** D3FEND range chaque défense dans une « tactique », déjà présente dans `data/rag/liens_d3fend.json` : rien à télécharger.
- *Observe :* tactique Detect.
- *Freine :* tactiques Isolate (filtrer, séparer) et Evict (couper un accès), et 6 mitigations ATT&CK choisies à la main (M1037, M1036, M1031, M1035, M1030, M1042), car ATT&CK ne leur donne pas de tactique.
- *Ni l'un ni l'autre :* double authentification, mots de passe plus forts, mises à jour. Elles protègent pour la prochaine fois, mais ne ralentissent pas l'attaque en cours.

### 21.3 Résultats

| | 47 déjà vus : avant | après | 20 nouveaux : avant | après |
|---|---:|---:|---:|---:|
| Fausses alertes avec un filtrage ou un blocage proposé | 7 | **1** | 3 | **3** |
| Nombre de ces filtrages ou blocages | 13 | 2 | 6 | 5 |
| Attaques avec une action qui freine | 5 sur 7 | **3 sur 7** | pas d'attaque | pas d'attaque |
| Vérification du RF quand il nomme une attaque | 0 sur 7 | 7 sur 7 | aucun cas | aucun cas |
| ID hors liste | 0 | 0 | 0 | 0 |
| Rapports avec un chiffre non vérifié | 4 | 5 | 0 | 0 |
| Coût d'un incident complet, Enquêteur compris | 0,0038 $ | 0,0038 $ | 0,0038 $ | 0,0037 $ |
| Durée d'un incident complet | 25 s | 26 s | 24 s | 23 s |

- **Les règles A et C sont garanties par le code.** Leurs chiffres vérifient que le code marche. Ils ne prouvent pas que le LLM est meilleur.
- **Les 47 incidents ont servi à trouver les défauts,** donc leur résultat est optimiste. Les 20 nouveaux n'avaient jamais été donnés à un agent (graine 21, tirés parmi 137).
- **Le LLM a suivi les consignes :** le code n'a rien eu à corriger sur 23 incidents.
- **Pannes simulées :** 24 sur 24 arrivent à l'analyste. **Masquage :** 0 fuite dans 558 textes envoyés.
- **L'Enquêteur v4 sur les 20 nouveaux :** 16 fausses alertes écartées, 1 « incertain », 3 « attaque » à tort. Sur les 40 précédentes : 28, 11 et 1.
- **Coût de l'étape : 0,0628 $** pour 106 appels (limite : 0,25 $). Total du projet : **0,537 $ sur 10 $**.

### 21.4 Problèmes qui restent

1. **Sur les nouveaux incidents, il n'y a presque pas de progrès.** Les 3 filtrages à tort viennent de fausses alertes que l'Enquêteur classe « attaque ». La règle A ne s'applique qu'à « incertain ».
2. **La règle B aggrave un cas :** incident_45, une fausse alerte classée « attaque », passe de 1 à 2 actions qui freinent.
3. **La règle A retire une bonne action à 2 vraies attaques :** ftp_patator et ssh_patator, classées « incertain », perdent le verrouillage de compte. C'était écrit avant la mesure.
4. **dos_goldeneye n'est pas corrigé :** il est « incertain », donc sans action qui freine.
5. **Un critère écrit avant est raté :** 5 rapports avec un chiffre non vérifié au lieu de 4. Le chiffre est « 530 », le code FTP d'un échec de connexion : il est juste, mais il ne vient pas des données.

**Corrections possibles, non faites (elles demanderaient une nouvelle mesure) :**
- Pour 1 et 2 : si la décision est « attaque » et que le RF dit « inconnu », mettre une vérification en premier et marquer l'action qui freine « à confirmer avant ». Les 4 fausses alertes classées « attaque » sont dans ce cas. Ne pas interdire l'action, car une attaque nouvelle a aussi l'étiquette « inconnu ».
- Pour 3 et 4 : si l'enquête est « incertaine » mais que le RF nomme une attaque, montrer l'action qui freine comme « possible seulement si la vérification confirme ».

### 21.5 Limites

- 7 attaques seulement, déjà vues, et aucune dans le nouveau groupe. 20 incidents, c'est peu.
- La liste des actions qui freinent est un choix écrit à la main.
- Le filtre des verbes interdits ne connaît que les verbes de sa liste.
- Si l'agent Réponse est en panne, la règle B ne s'applique pas : des vérifications générales et la raison de la panne sont données.
- Val a aussi servi à choisir les seuils du ML : les 20 incidents sont nouveaux pour les agents seulement.

---

## Étape 22 · 28 décembre 2026 · L'interface de l'analyste (Streamlit)

### 22.1 Ce qui a été fait

- **Décisions de Bedis :** agent Réponse v2 dans l'interface, et « à confirmer avant » pour toute action qui change le système (d'abord limité à celles qui freinent, élargi après relecture, voir 22.6).
- **Créés :**
  - `src/isocrates/app/prepare_replay.py` : prépare le fichier lu par l'interface ;
  - `src/isocrates/app/logic.py` : les règles et le journal des décisions, sans affichage ;
  - `src/isocrates/app/interface.py` : l'affichage, sans règle ;
  - `src/isocrates/app/.streamlit/config.toml` : seulement sur cet ordinateur (127.0.0.1), port 8501, pas de statistiques envoyées ;
  - `tests/test_verbes.py` et `tests/test_interface.py`.
- **Modifiés :** `response_agent_v2.py` (liste de mots seulement), `README.md`, `CLAUDE.md`.
- **Inchangés :** l'Enquêteur v4, la version a), la méthode C, toutes les consignes du LLM.
- **Pas de notebook** pour cette étape : c'est un programme, pas une mesure. Les tests en tiennent lieu.
- **Coût : 0 $.** Total du projet : 0,536896 $, 895 appels, avant comme après.

### 22.2 Le filtre des verbes interdits

- Il refuse maintenant aussi « blocage », « on bloque », « filtrage », « isolement », « en quarantaine »... Il accepte « exfiltration » et « échecs isolés ».
- **Résultats de 07f inchangés :** 0 changement sur les 49 vérifications et observations du cache. Le notebook 07f, rejoué dans une copie temporaire, donne exactement les mêmes sorties. Pour 07e, seuls changent « Validé par Bedis » et les totaux de dépense, comme à l'étape 21.
- **Deux garanties différentes, à ne pas confondre :**
  - **les identifiants** des actions (M1037, D3-NTF...) sont garantis par le code : un ID hors de la liste officielle est toujours retiré ;
  - **les phrases** sont contrôlées avec une liste de mots. Une demande tournée autrement peut passer (« empêche machine_A de communiquer »).

### 22.3 Comment ça marche

1. `prepare_replay.py` rejoue les 47 + 20 incidents de val avec le cache et écrit `data/app/rejeu.json`. Un appel absent du cache serait bloqué, et le script s'arrêterait.
2. L'interface lit seulement ce fichier. Elle n'appelle jamais le LLM : ni clé ni internet.
3. **Le rang de priorité** (`rang_combine`) n'avait pas été enregistré pour val. Il est recalculé avec le code existant sur les 197 incidents de val. Contrôle : les 7 attaques ont les mêmes rangs qu'au notebook 05b (1, 3, 4, 22, 49, 59, 75).
4. **La vraie étiquette** n'est ni dans ce fichier, ni à l'écran.
   - **Numéros neutres :** l'écran montre `cas_01` à `cas_67`, dans l'ordre d'arrivée. L'identifiant d'origine (`incident_35`) reste dans `rejeu.json` et dans le journal des décisions, pour le notebook 08.
5. **Le code ajoute, sans LLM, au moment de la préparation :**
   - deux vérifications générales aux 4 incidents « attaque » qui n'en avaient aucune (45, 106, 107, 108) ;
   - deux vérifications générales aux 44 fausses alertes écartées, avec la mention « ajoutée par le code » ;
   - une action qui freine, « possible seulement si la vérification confirme », à 3 incidents « incertain » : ftp_patator et ssh_patator (M1036), dos_goldeneye (M1037) ;
   - rien pour heartbleed, car sa technique est incertaine. L'écran le dit.

### 22.4 La règle « à confirmer avant »

- **Actions concernées (champ `a_confirmer`) :** toutes, sauf les vérifications et les observations. Il y en a 15 dans le rejeu : 14 qui freinent l'attaque, et la double authentification (D3-MFA, incident_45), qui change le système sans freiner. L'écran dit lequel des deux cas s'applique (champ `freine`).
- **Pour approuver une telle action, il faut deux choses :**
  1. une vérification **du même incident** marquée « confirme l'attaque » ;
  2. que l'incident ne soit pas conclu « fausse alerte ».
- Le contrôle est dans `record_decision`, la fonction qui écrit dans le journal. Le bouton grisé n'est qu'une aide.
- **Si l'une des deux conditions disparaît après l'approbation,** celle-ci devient **« suspendue »**. Rétablir la condition ne la rend pas : l'analyste doit approuver une deuxième fois.
- Rejeter une action, ou approuver une observation, reste toujours possible.
- **Journal** `data/app/decisions.jsonl` : une ligne ajoutée par décision, jamais modifiée. L'état affiché est recalculé en relisant toutes les lignes. Une ligne abîmée est ignorée, comptée et signalée.
- Si le texte d'une action change dans le rejeu, l'ancienne décision ne s'applique plus à elle.

### 22.5 Tests

- **23 tests sur 23 réussis**, sans LLM, en 8 secondes environ : 3 pour le filtre, 20 pour l'interface.
- L'appel direct de la fonction est refusé pour les 15 actions à confirmer du rejeu, sans confirmation.
- Le test des numéros ouvre les 67 pages et y cherche un identifiant d'origine (rapport, liste, historique, noms des boutons). Contrôle : si on retire le remplacement, ce test échoue bien.
- Les tests écrivent dans un dossier temporaire. Ils vérifient que le vrai journal et les dépenses ne changent pas, et qu'aucune connexion ne part vers l'extérieur.
- L'interface a été lancée pour de vrai : elle répond sur http://localhost:8501, écoute seulement sur 127.0.0.1, et s'affiche dans un navigateur Windows. Elle a ensuite été arrêtée. Après les corrections de 22.6, elle a été relancée et répond toujours (contrôle par commande, pas dans un navigateur).

### 22.6 Quatre problèmes trouvés à la relecture, et corrigés

| Problème | Correction |
|---|---|
| On pouvait conclure « fausse alerte » et approuver quand même un filtrage | Approbation refusée, et approbation déjà donnée suspendue |
| La double authentification pouvait être approuvée sans confirmation | Toute action qui change le système est à confirmer |
| Une fausse alerte écartée n'avait aucune vérification : rien pour contrôler l'Enquêteur | Deux vérifications générales, ajoutées par le code |
| Les numéros 101 à 120, tous sans attaque, donnaient la réponse | Numéros neutres `cas_01` à `cas_67`, aussi dans les textes du LLM qui citaient l'identifiant |

- **Fichiers changés :** `logic.py`, `prepare_replay.py`, `interface.py`, `tests/test_interface.py`. Les agents et les consignes ne changent pas.
- **Rejeu préparé de nouveau avec le cache (0 $).** Comparé à l'ancien : les rapports et les éléments déjà présents sont identiques. Seuls les ajouts prévus changent.

### 22.7 Limites

1. **N'importe quelle vérification confirmée suffit,** même une vérification générale. Le code ne sait pas si l'analyste l'a vraiment faite.
2. **Les vérifications des fausses alertes écartées sont générales,** les mêmes pour les 44. Et si l'analyste conclut « attaque », aucune action n'est proposée : les agents ne sont pas relancés.
3. **Les fausses alertes écartées ne sont pas dans « À lire » :** l'analyste doit aller les ouvrir lui-même.
4. **Les numéros sont neutres à l'écran seulement.** Une personne qui ouvre `rejeu.json` ou ce journal peut retrouver l'identifiant. Et si la liste des incidents change, les numéros `cas_` changent aussi : pour l'évaluation, utiliser l'identifiant d'origine.
5. **Un seul analyste :** ni compte, ni mot de passe, ni nom dans le journal. Le programme ne modifie jamais une ligne, mais une personne peut ouvrir le fichier et le changer.
6. **C'est un rejeu :** 67 incidents choisis, avec toutes les attaques de val. La proportion d'attaques n'est pas celle d'une vraie journée.
7. **Aucun analyste ne l'a encore essayée :** les tests prouvent que les règles marchent, pas que l'interface aide à mieux décider.

---

## Étape 23 · 28 décembre 2026 · Notebook 08 : évaluation finale

### 23.1 Ce qui a été fait

- **Créés :** `notebooks/08_evaluation.ipynb` (exécuté en entier, environ une minute), `src/isocrates/evaluation.py` (intervalles, comparaisons, relecture des anciens notebooks), `tests/test_evaluation.py` (5 tests), et 4 figures : `reports/08_detection.png`, `08_tri_incidents.png`, `08_configurations.png`, `08_intervalles.png`.
- **Modifiés :** `JOURNAL.md`, `CLAUDE.md`, `README.md`.
- **Inchangés :** les modèles, les seuils, les consignes, les agents et les autres notebooks.
- **Coût : 0 $.** L'API est bloquée, toutes les réponses viennent du cache. Total du projet, avant comme après : 0,536896 $, 895 appels.
- **Test final (07d) :** seulement relu. Aucun réglage n'en est tiré.

### 23.2 Explication simple pour la professeure

Le système a trois étages. Le ML repère les flux suspects et les regroupe en incidents. Un tri choisit les incidents à lire en premier. Le LLM écarte ensuite une partie des fausses alertes et propose des actions. L'humain décide.

**Ce qu'on a mesuré à la fin :** sur jeudi et vendredi, 655 443 flux deviennent 487 incidents. Le tri en garde 185, sans perdre une des 13 attaques. Sur les 50 incidents du test final, le LLM n'en perd aucune non plus et réduit un peu plus la lecture.

**Pourquoi il faut rester prudent :** il n'y a que 13 attaques au test final et 7 sur val.
- **L'intervalle à 95 %** dit quels taux restent possibles. « 0 attaque perdue sur 13 » reste compatible avec un vrai taux allant jusqu'à 23 %.
- **Le test de McNemar** compare deux versions sur les mêmes incidents. S'il y a 3 incidents dans un sens et 0 dans l'autre, c'est comme obtenir 3 fois « pile » de suite : cela arrive souvent (p = 0,25).

### 23.3 Résultats

| Question | Réponse | Chiffre | Solidité |
|---|---|---|---|
| Modèle pour les attaques connues | presque égaux, RF gardé car explicable | macro-F1 test_connu : 0,957 contre 0,933 pour le MLP (ordre inverse sur val) | faible |
| Modèle pour les attaques inconnues | autoencodeur, sauf attaques web | rappel moyen test_inconnu : 0,47 contre 0,09 | forte |
| Le tri garde-t-il les attaques ? | oui | 487 → 185 incidents, 13 attaques sur 13 | moyenne |
| Reste-t-il trop de fausses alertes ? | oui | 93 % des incidents lus | forte |
| Le LLM perd-il des attaques ? | aucune vue | 0 sur 13 (0 à 23 %) | moyenne |
| Gain du LLM après le tri | petit | 33 → 27 incidents sur 50 | moyenne |
| Les outils de v4 aident-ils ? | non prouvé | 8 attaques reconnues contre 5, p = 0,25 | faible |
| L'étiquette du RF aide-t-elle ? | pour la technique, peut-être | 6 techniques justes contre 3 sur 7, p = 0,25 (val) | faible |
| Le RAG améliore-t-il les réponses ? | non montré | 20 sur 20 pour A, B et C | faible |
| Actions officielles | oui, garanti par le code | 0 ID inventé ou hors liste (val) | forte |
| Réponse v2 meilleure que v1 ? | pas sur de nouveaux cas | filtrages à tort : 3 → 3 sur 20 (val) | faible |
| Pannes simulées | l'incident arrive toujours à l'analyste | 42 sur 42 | forte |
| Le LLM répond-il toujours pareil ? | non | a) change 4 fois sur 14 ; v4 non mesuré à cette étape, **mesuré à l'étape 24** (val) | moyenne |
| Coût | très bas | 0,0038 $ par incident à lire (val) | forte |

**Les 6 configurations du test final (50 incidents, 0 attaque perdue partout) :**

| | À lire, sans tri | À lire, avec tri |
|---|---:|---:|
| ML seul | 50 | 33 |
| a) ML + LLM sans outils | 35 | 29 |
| v4 : ML + Enquêteur | 32 | 27 |

**Estimation ajoutée :** les 20 fausses alertes du budget ont été tirées au hasard. On peut donc estimer que « tri + v4 » laisserait environ 133 incidents à lire sur les 185 de test_inconnu, entre 96 et 160. C'est un calcul, pas une mesure.

### 23.4 Ce qui est nouveau dans cette étape

1. **Aucune des 11 comparaisons annoncées n'est prouvée** quand on tient compte du nombre de tests. Deux donnent un indice : la méthode C fournit plus souvent la bonne fiche que B (p = 0,016), et v2 propose moins de filtrages sur les incidents déjà vus (p = 0,031). Le second effet est imposé par le code.
2. **Il n'y a pas de vrai « LLM seul ».** La version a) reçoit des incidents déjà préparés par le ML. On l'appelle donc « ML + LLM sans outils ». Un LLM qui lirait les flux bruts n'a pas été mesuré. `CLAUDE.md` est corrigé.
3. **Le LLM change d'avis.** Les 7 attaques de val avaient été données deux fois à la version a), avec un texte identique au numéro près. Sa décision change 4 fois sur 14, toujours entre « attaque » et « incertain ». C'est du même ordre que les écarts entre a) et v4.

### 23.5 Écarts avec les anciens chiffres

23 lignes du journal sur 24 sont retrouvées par le code.

| Écart | Explication |
|---|---|
| Étape 19.5 : coût de v4, étiquette cachée, 0,092 $ | la bonne valeur est 0,091 $ : le nombre avait été arrondi deux fois |
| 895 appels payés, mais 878 réponses dans le cache | 17 appels (0,0075 $) n'ont pas de réponse gardée. Cause non vérifiée : peut-être des demandes identiques lancées en parallèle, ou des essais. Aucun résultat n'en dépend |

### 23.6 Ce que le projet ne prouve pas

- Que le système marche sur un autre réseau : un seul banc d'essai, 5 jours.
- Que le LLM ne perd jamais d'attaque, ou que v4 bat a).
- Que ISOCRATES bat un LLM seul : ce n'est pas mesuré.
- Que les agents ATT&CK et Réponse marchent sur des attaques inconnues : ils n'ont été mesurés que sur val.
- Que l'analyste gagne du temps : aucun analyste n'a essayé l'interface.

### 23.7 Expériences possibles ensuite (non lancées)

*Mise à jour : l'expérience a) a été faite à l'étape 24.*

| Expérience | Coût estimé | Intérêt |
|---|---:|---|
| **a) relancer v4 5 fois sur les 47 incidents de val** | **0,36 $** | **le plus utile : mesure si ses réponses changent** |
| b) méthodes A et C sur les 7 attaques de val | 0,02 $ au plus | moyen : 7 attaques seulement |
| c) v4 avec un modèle plus grand, une fois sur val | 1,42 $ (Sonnet 5.6) ou 2,84 $ (Opus 5.6) | moyen, et au-dessus de la limite de 0,50 $ |

Pour a), il faut un dossier de cache par répétition, sinon le cache redonne la même réponse. Pour c), on suppose le même nombre de tokens.

### 23.8 Limites

- Les intervalles supposent des incidents indépendants. Certains sont liés (5 portscans de la même machine) : les vrais intervalles sont donc plutôt plus larges.
- La solidité (forte, moyenne, faible) est un jugement écrit par Claude, avec des critères donnés dans le notebook.
- Certains contrôles (pannes, masquage) et les résultats du RAG sont lus dans les sorties des anciens notebooks, pas refaits.

---

## Étape 24 · 28 décembre 2026 · Notebook 09 : l'Enquêteur v4 donne-t-il toujours la même réponse ?

### 24.1 Ce qui a été fait

- **Créés :** `notebooks/09_stabilite_enqueteur.ipynb`, `src/isocrates/agents/repeat.py` (répétitions, verrou, limite de dépense, vote), `tests/test_repeat.py` (6 tests), `eval/regles_stabilite_v4.json` (règles écrites avant les appels), `eval/stabilite_v4_resultats.json` (toutes les décisions), `reports/09_stabilite_v4.png`. Pour le complément (24.7) : `eval/stabilite_v4_cachee_resultats.json`, `reports/09_stabilite_v4_cachee.png`.
- **Modifiés :** `JOURNAL.md`, `CLAUDE.md`, `README.md`, `eval/depenses_llm.json`, et une note datée dans le notebook 08 (ses calculs et ses sorties ne changent pas).
- **Inchangés :** l'Enquêteur v4, ses consignes, ses outils, `llm.py` et le pipeline.
- **Données :** seulement val. Première mesure : étiquette du RF visible (24.3). Complément : étiquette cachée, 7 attaques (24.7). 47 incidents (7 attaques, 40 fausses alertes) et les 20 fausses alertes de l'étape 21.
- **Répétitions, fixées avant les appels :** 5 réponses pour les 67 incidents, 20 pour les 7 attaques. La réponse déjà dans le cache compte comme la première.

### 24.2 Explication simple pour la professeure

Un LLM choisit ses mots en partie au hasard. Si on lui donne deux fois le même incident, il peut répondre autrement. Jusqu'ici, chaque résultat de v4 venait d'une seule réponse. On a donc reposé exactement la même question plusieurs fois, sans rien changer d'autre.

Il y a deux sortes de changement :
- entre « attaque » et « incertain » : l'analyste lit l'incident dans les deux cas, donc c'est peu grave ;
- entre « fausse alerte » et le reste : l'incident est lu ou non selon le hasard. Pour une attaque, ce serait grave.

### 24.3 Résultats

**1. La décision est-elle toujours la même ? (5 réponses)**

| | Même décision | Même tri (toujours écarté ou toujours gardé) |
|---|---:|---:|
| Attaques | 6 sur 7 (49 à 97 %) | 7 sur 7 (65 à 100 %) |
| Fausses alertes | 39 sur 60 (52 à 76 %) | 43 sur 60 (59 à 81 %) |

Donc **17 fausses alertes sur 60 sont lues ou non selon le hasard du LLM**.

**2. Une attaque est-elle parfois écartée ? Non, jamais vu (20 réponses par attaque)**

| Attaque | « attaque » | « incertain » | « fausse alerte » |
|---|---:|---:|---:|
| dos_slowhttptest | 19 | 1 | 0 |
| dos_hulk | 18 | 2 | 0 |
| dos_slowloris | 17 | 3 | 0 |
| dos_goldeneye | 16 | 4 | 0 |
| ftp_patator, ssh_patator, heartbleed | 0 | 20 | 0 |

L'unité est l'attaque : 0 sur 7, intervalle de 0 à 35 %. Ce ne sont pas 140 preuves.

**3. Le bilan de chaque répétition**

| | Minimum | Maximum | Moyenne | Étape 17 (répétition 1) |
|---|---:|---:|---:|---:|
| À lire sur 47 | 17 | 20 | 18,8 | 19 |
| À lire sur 67 | 21 | 26 | 23,8 | 23 |
| Attaques perdues | 0 | 0 | 0 | 0 |

En moyenne, v4 écarte 72 % des 60 fausses alertes (62 à 81 %).

**4. Piste : plusieurs réponses par incident** (calculé après coup, ce n'est pas un résultat prouvé)

| | À lire sur 67 | Attaques perdues | Coût par incident |
|---|---:|---:|---:|
| Une seule réponse | 23,8 | 0 | 0,0015 $ |
| Vote sur 3 | 23,3 | 0 | 0,0045 $ |
| Vote sur 5 | 23,0 | 0 | 0,0076 $ |
| Écarté seulement si les 3 réponses sont d'accord | 30,5 | 0 | 0,0045 $ |
| Écarté seulement si les 5 réponses sont d'accord | 33,0 | 0 | 0,0076 $ |

Le vote ne change presque rien. La règle prudente fait lire environ 7 à 9 incidents de plus, sans rien sauver ici. **Le pipeline ne change pas.**

### 24.4 Ce qu'il faut retenir

1. **v4 n'est pas stable incident par incident, mais son bilan l'est à peu près.**
2. **Le résultat sur les attaques est moins fort qu'il n'en a l'air.** La consigne de v4 dit : si le RF nomme une attaque, réponds au moins « incertain ». Or le RF nomme les 7 attaques de val, et aucune des 60 fausses alertes. On a donc surtout montré que v4 suit cette consigne à chaque fois. **Cette première mesure ne dit pas s'il écarterait parfois une attaque inconnue du RF** (voir le complément, 24.7). Ce constat n'était pas prévu dans les règles, il a été ajouté après la mesure.
3. **Cela compte pour le test final :** d'après l'étape 19, le RF n'y nommait que 6 attaques sur 13. Les 7 autres n'avaient pas cette protection, et chacune n'a reçu qu'une réponse par version.
4. **Trois attaques sont « incertain » 20 fois sur 20.** Ce n'est pas de la malchance : v4 ne conclut jamais « attaque » sur elles.
5. **v4 contre a) :** a) laissait 21 incidents à lire sur 47, juste au-dessus du maximum de v4 (20). Mais a) n'a été mesurée qu'une fois : l'avantage de v4 reste petit et non prouvé.

### 24.5 Contrôles et coût de la première mesure

- **Même demande :** l'empreinte de la première demande est identique dans les 440 enquêtes. Les 373 nouvelles réponses sont bien différentes de la première.
- **Aucun refus,** aucune réponse coupée. Le code a changé 11 décisions sur 440 (chiffre introuvable ou moins de deux preuves).
- **Coût : 0,5705 $** pour 788 appels, sur 0,70 $ autorisés (estimation : 0,58 $). Total du projet : 0,536896 $ avant, **1,107407 $ après** (1 683 appels).
- **Aucun appel perdu :** 788 réponses gardées pour 788 appels comptés, et la même somme à 0,00001 $ près (arrondis).
- **34 tests réussis** (28 anciens, 6 nouveaux, dont 2 pour le complément).
- Relancer le notebook 09 coûte 0 $ : l'API est bloquée dès que le fichier des résultats existe. Si on relance le notebook 08, il affichera le nouveau total des dépenses.

### 24.6 Limites

- Aucune vraie attaque inconnue du RF n'est mesurée : le complément (24.7) les imite seulement.
- 7 attaques seulement, déjà utilisées pour régler l'Enquêteur. Répéter donne plus de réponses, pas plus d'attaques.
- Avec 5 réponses, un incident « stable » pourrait changer à la 6e : la part d'incidents instables est un minimum.
- Toutes les réponses datent du même jour, avec un seul modèle.
- Le test final n'est pas répété : ses chiffres viennent d'une seule réponse par incident.

### 24.7 Complément : les 7 attaques avec l'étiquette du RF cachée

**Décidé après avoir vu les premiers résultats**, puis écrit dans `eval/regles_stabilite_v4.json` avant tout appel.

**Pourquoi :** dans la première mesure, la consigne interdisait d'écarter les 7 attaques, car le RF les nommait. On remplace donc l'étiquette du RF par « inconnu », comme à l'étape 17. v4 a alors le droit de les écarter. 10 réponses par attaque, celle de l'étape 17 compte comme la première.

**Résultat : aucune attaque n'est écartée, dans aucune des 10 réponses.** Même nombre de réponses (10) dans les deux modes :

| Attaque | Cachée : « attaque » | Cachée : « incertain » | Cachée : « fausse alerte » | Visible : « attaque » | Visible : « incertain » | Visible : « fausse alerte » |
|---|---:|---:|---:|---:|---:|---:|
| dos_slowhttptest | 9 | 1 | 0 | 10 | 0 | 0 |
| dos_hulk | 8 | 2 | 0 | 10 | 0 | 0 |
| dos_slowloris | 8 | 2 | 0 | 10 | 0 | 0 |
| dos_goldeneye | 6 | 4 | 0 | 6 | 4 | 0 |
| ftp_patator, ssh_patator, heartbleed (chacune) | 0 | 10 | 0 | 0 | 10 | 0 |

L'unité est l'attaque : 0 sur 7, intervalle de 0 à 35 %. Pour une attaque donnée, 0 fois sur 10 laisse un vrai taux possible jusqu'à 28 %.

**Ce que cela veut dire :**
1. Le « 0 attaque écartée » ne vient pas seulement de la consigne : v4 garde aussi ces attaques quand rien ne l'y oblige.
2. Sans l'étiquette, il dit un peu moins souvent « attaque » (31 réponses sur 70, contre 36). L'écart est trop petit pour conclure, et l'analyste lit l'incident dans les deux cas.
3. **Le « 0 attaque perdue sur 13 » du test final devient plus crédible, mais n'est pas prouvé.** Son intervalle reste de 0 à 23 %. 7 de ces 13 attaques n'étaient pas nommées par le RF et n'ont reçu qu'une réponse de v4.
4. La règle prudente devait être calculée seulement pour les attaques parfois écartées. Il n'y en a pas, donc rien à calculer. **Le pipeline ne change pas.**

**Limites :** cacher l'étiquette d'une attaque connue **imite** une attaque inconnue du RF, mais n'en est pas vraiment une. Les attaques de jeudi et vendredi (portscan, bot, web) sont d'autres types. De plus, ces 7 attaques ont servi à régler l'Enquêteur, et sa consigne cite même le signe qui décrit heartbleed.

**Contrôles :** même première demande dans les 70 enquêtes, aucun nom d'attaque dans ce que le LLM a reçu, 63 nouvelles réponses toutes différentes de la première, aucun refus. Le code a changé 1 décision, d'« attaque » à « incertain » : il n'a donc sauvé aucune attaque.

**Coût du complément : 0,1103 $** pour 146 appels (estimation : 0,106 $), 146 réponses gardées et la même somme. Étape 24 en tout : **0,6808 $**, sous l'arrêt automatique de 0,69 $. Total du projet : 1,107407 $ avant, **1,217683 $ après** (1 829 appels). Les incidents ont été traités un par un, car 5 en même temps auraient bloqué la dernière répétition : environ 12 minutes.

---

## Étape 25 · 29 décembre 2026 · Notebook 03b : XGBoost ou Random Forest ?

### 25.1 Ce qui a été fait

Bedis a demandé de comparer XGBoost au Random Forest (RF) sur les attaques connues, et de l'utiliser s'il est vraiment meilleur. **Réponse : non, le RF est gardé.**

- **Créés :** `notebooks/03b_xgboost_vs_rf.ipynb`, `src/isocrates/ml/boosting.py`, `tests/test_boosting.py` (6 tests), `eval/regles_xgboost_vs_rf.json` (règles, écrites avant tout entraînement), `eval/xgboost_vs_rf_decision.json` (décision, écrite avant d'ouvrir les tests), `reports/03b_xgboost_vs_rf.png`, `reports/03b_fenetres_shap.png`, `requirements-gpu.txt`.
- **Non versionnés :** `models/03b_resultats.joblib` et `models/03b_modeles.joblib`, pour relancer le notebook en moins d'une minute.
- **Modifiés :** `JOURNAL.md`, `CLAUDE.md`, `README.md`.
- **Inchangés :** les modèles du pipeline, les autres notebooks, l'environnement conda.
- **Coût :** 0 $, aucun appel au LLM. Environ 40 minutes de calcul sur 10 cœurs.

**Nouvel environnement :** `~/envs/isocrates-gpu`, car l'environnement conda n'a pas XGBoost. Mêmes versions de numpy, pandas, scikit-learn et shap. Contrôle : le RF de graine 0 réentraîné là-bas donne exactement les mêmes prédictions sur val que `models/rf.joblib`.

### 25.2 Notions utiles

- **XGBoost :** des arbres de décision construits l'un après l'autre, chacun corrigeant les erreurs des précédents. Dans un RF, les arbres sont construits séparément puis votent.
- **Arrêt automatique :** on cesse d'ajouter des arbres quand la perte (l'erreur que le modèle cherche à réduire) ne baisse plus sur val.
- **Variation entre graines :** le score change un peu selon le hasard de l'entraînement. Un écart plus petit que cette variation ne prouve rien.

### 25.3 Protocole

- Réglages choisis sur **val seulement**, critère : macro-F1 sans heartbleed. Le notebook 03 avait choisi avec heartbleed ; sans lui, il aurait gardé le même RF.
- XGBoost : 12 essais. RF : 6 essais de contrôle, en plus des 6 du notebook 03. Aucun poids de classe pour les deux.
- 5 graines. **XGBoost est « meilleur » seulement si** son gain dépasse la variation entre graines **et** s'il ne perd pas plus de 0,01 de F1 sur une classe.
- **Un piège évité :** sans tirage au hasard, XGBoost donne le même modèle pour toutes les graines, donc une variation nulle. On lui fait tirer 80 % des lignes et des colonnes.
- Les tests sont mesurés une fois, après la décision. **Ils ont déjà servi à d'autres mesures du projet :** ils décrivent, ils ne prouvent pas.

Réglages retenus : profondeur 10, taux d'apprentissage 0,1, `min_child_weight` 1, 63 à 92 arbres par classe.

### 25.4 Résultats

Moyenne [minimum ; maximum] sur 5 graines :

| | RF gardé | XGBoost |
|---|---|---|
| **Macro-F1 val (décide)** | **0,972 [0,970 ; 0,973]** | **0,954 [0,947 ; 0,964]** |
| dos_goldeneye, val | 0,999 | 0,894 |
| dos_slowloris, val | 0,982 | 0,981 |
| dos_slowhttptest, val | 0,834 | 0,829 |
| ssh_patator, val | 0,989 | 0,979 |
| Fausses alertes, val (149 818 flux normaux) | 12 | 20 |
| Macro-F1 test_connu | 0,954 [0,950 ; 0,957] | 0,947 [0,933 ; 0,967] |
| dos_slowloris, test_connu | 0,855 [0,827 ; 0,868] | 0,780 [0,675 ; 0,884] |
| dos_slowhttptest, test_connu | 0,857 [0,811 ; 0,875] | 0,862 [0,832 ; 0,890] |
| ssh_patator, test_connu | 0,974 | 0,993 |
| Entraînement | 22 s | 18 s |
| Prédiction de 100 000 flux | 0,11 s | 0,08 s |
| Taille | 1,3 Mo | 0,3 Mo |

**Décision :** écart de −0,0175, variation de 0,0166. Les deux conditions sont fausses (pertes nettes sur dos_goldeneye et ssh_patator).

**Attaques inconnues, part des flux signalés, avec puis sans les 4 colonnes de fenêtre :**

| | RF avec | RF sans | XGBoost avec | XGBoost sans |
|---|---:|---:|---:|---:|
| ddos | 97,3 % | 16,7 % | 2,7 % | 99,9 % |
| portscan | 0,03 % | 0,1 % | 84,2 % | 0,5 % |
| webattack_bruteforce | 10,7 % | 1,3 % | 43,9 % (0,1 à 88,9) | 2,5 % |
| webattack_xss | 11,2 % | 0,3 % | 50,1 % (0,5 à 97,0) | 1,8 % |
| bot | 0 % | 0 % | 0 % | 0 % |

### 25.5 Ce qu'il faut retenir

1. **L'écart sur val vient presque entièrement de dos_goldeneye.** XGBoost prend 190 de ses 1 015 flux pour du trafic normal, dont 180 dans la même minute. Sans cette attaque, l'écart tombe à 0,003. XGBoost n'est donc pas mauvais partout.
2. **Sur test_connu, c'est une égalité.** XGBoost y est toutefois moins stable, surtout sur dos_slowloris.
3. **XGBoost dépend beaucoup des fenêtres** pour les attaques inconnues : retirer 4 colonnes inverse ses résultats sur le portscan et le DDoS. Les 84 % de portscan sont presque tous appelés « dos_hulk », et l'autoencodeur les voit déjà. Ce n'est pas un avantage fiable.
4. **SHAP :** 5 colonnes communes dans les deux « top 10 ». XGBoost mise surtout sur `w_conn` (24 %) et `dst_port` (20 %), le RF répartit mieux (8 % au plus).
5. **Le RF n'a pas perdu à cause de sa petite grille :** le meilleur RF de contrôle obtient 0,975, soit 0,003 de mieux, moins que la variation entre graines, et il est environ 9 fois plus lent. On garde le RF actuel.

### 25.6 Phrase pour la professeure

> « Pourquoi pas XGBoost ? Nous l'avons testé avec 12 réglages et 5 graines, et une règle écrite d'avance. Sur la validation, il fait un peu moins bien que le Random Forest (0,954 contre 0,972), surtout parce qu'il rate une partie d'une attaque, dos_goldeneye. Sur le test connu, les deux sont à égalité. Nous gardons donc le Random Forest, qui est aussi plus stable d'une graine à l'autre. »

### 25.7 Limites

- L'écart dépend d'une attaque et presque d'une minute. Un autre réseau pourrait donner un autre ordre.
- La cause des erreurs sur dos_goldeneye n'est que partiellement connue : sans les fenêtres, son F1 remonte de 0,894 à 0,934 seulement.
- Petite grille, réglages choisis avec une seule graine. Une recherche plus large pourrait améliorer XGBoost. Le laisser aller jusqu'à 500 arbres ne suffit pas (0,964 au mieux).
- Trois diagnostics ont été ajoutés après coup : la courbe des arbres, dos_goldeneye, et les noms donnés aux attaques inconnues.
- SHAP est calculé sur une seule graine. heartbleed (2 flux en val) ne permet aucune conclusion.

**Tests :** 40 au total. Dans l'environnement conda, 34 réussis et 6 sautés (ils ont besoin de XGBoost) ; ces 6 réussissent dans `~/envs/isocrates-gpu`.

---

## Étape 26 · 29 décembre 2026 · Notebook 04d : un Transformer qui lit la suite des flux

### 26.1 Ce qui a été fait

Bedis a demandé d'essayer un modèle de deep learning qui lit les flux d'une même machine dans l'ordre du temps, et de le comparer à l'autoencodeur. **Réponse : il n'aide pas. L'autoencodeur est gardé, le pipeline ne change pas.**

- **Créés :** `notebooks/04d_transformer_sequences.ipynb`, `src/isocrates/ml/sequences.py`, `tests/test_sequences.py` (12 tests), `eval/regles_transformer_sequences.json` (règles, écrites avant tout entraînement complet), `eval/transformer_sequences_decision.json` (décision, écrite avant d'ouvrir les tests), `reports/04d_schema.png`, `04d_detection.png`, `04d_exemples.png`.
- **Non versionné :** `models/04d/` (119 Mo), un fichier par entraînement. Le notebook se relance alors en 2 à 3 minutes.
- **Modifiés :** `JOURNAL.md`, `CLAUDE.md`, `README.md`.
- **Coût :** 0 $, aucun appel au LLM. Environ 70 minutes de calcul, carte graphique et processeur en parallèle, dans `~/envs/isocrates-gpu`.

### 26.2 Notions utiles

- **Transformer :** un réseau qui lit une suite d'éléments. Son mécanisme d'**attention** choisit quels éléments du passé comptent pour l'élément actuel.
- **Histoire :** les flux précédents de la même IP source, le même jour, dans le même ensemble. Ici 31 au plus.
- **Goulot :** le flux jugé est résumé en 8 nombres, pour que le réseau ne puisse pas le recopier tel quel.
- **Prédiction :** l'autre façon d'empêcher la copie. Le flux jugé est caché et deviné depuis le passé.
- **Contrôle sans histoire :** le même réseau, entraîné avec le flux jugé seul. La différence entre les deux donne l'effet de l'histoire.

### 26.3 Protocole

- Entraînement sur le trafic normal de train, seuil au 99e percentile du trafic normal de val, critère du notebook 04 (rappel moyen sans heartbleed).
- 12 essais pour le Transformer, 8 pour l'autoencodeur de contrôle, puis 5 graines pour 4 modèles.
- **« Meilleur » seulement si** le gain dépasse la variation entre graines et si aucune attaque ne perd plus de 0,05.
- **Un piège de conception évité :** si le passé passait aussi dans le goulot, il ne pourrait pas aider, car la sortie ne verrait que le résumé. Seul le flux jugé y passe.
- **Les tests ont déjà servi et ont donné l'idée de ce modèle.** Ils décrivent, ils ne prouvent pas.

Réglages retenus : 31 flux précédents, goulot de 8, taille 32. La prédiction pure échoue (0 à 3 % de rappel moyen sur val).

### 26.4 Résultats

Moyenne [minimum ; maximum] sur 5 graines :

| | Autoencodeur du pipeline | Autoencodeur + 2 informations | Transformer sans histoire | Transformer avec histoire |
|---|---|---|---|---|
| **Rappel moyen val (décide)** | **0,873 [0,856 ; 0,889]** | 0,863 [0,847 ; 0,890] | 0,879 [0,869 ; 0,886] | **0,639 [0,474 ; 0,791]** |
| dos_goldeneye, val | 46,0 % | 35,9 % | 47,3 % | 10,2 % |
| dos_hulk, val | 99,9 % | 95,7 % | 100 % | 62,6 % |
| ftp_patator, val | 99,9 % | 100 % | 100 % | 69,6 % |
| ssh_patator, val | 97,3 % | 100 % | 100 % | 64,2 % |
| Rappel moyen test_connu | 0,968 | 0,899 | 0,978 | 0,645 |
| web bruteforce | 4,3 % | 5,3 % | 5,4 % | 5,4 % |
| web xss | 2,7 % | 2,8 % | 2,8 % | 2,8 % |
| **bot** | 70,1 % [19,6 ; 99,5] | 48,5 % [28,3 ; 63,8] | **99,9 % [99,7 ; 100]** | 88,6 % [66,5 ; 97,3] |
| ddos | 100 % | 99,9 % | 100 % | 91,7 % [74,5 ; 100] |
| portscan | 100 % | 100 % | 100 % | 100 % |
| Fausses alertes, test_inconnu | 1,4 % | 1,4 % | 1,3 % | 1,4 % |
| Paramètres | 11 222 | 11 480 | 33 080 | 34 072 |
| Entraînement | 1,5 min | 3,4 min | 2,6 min | 4,2 min |
| Score d'un flux | 1,4 µs (processeur) | 1,3 µs (processeur) | 1,7 µs (carte) | 4,0 µs (carte) |

**Incidents de test_inconnu, avec le RF :** les 6 attaques et les 5 machines de bot sont vues dans tous les cas.

| Détecteur | Incidents sans attaque |
|---|---|
| Autoencodeur | 468 [430 ; 503] |
| Transformer avec histoire (remplacer) | 433 [423 ; 456] |
| Autoencodeur OU Transformer, seuils stricts (compléter) | 486 [466 ; 500] |

### 26.5 Ce qu'il faut retenir

1. **L'histoire fait baisser la détection de 0,24 sur val.** La meilleure graine avec histoire (0,791) reste sous la pire graine des autres modèles (0,847).
2. **Pourquoi :** le passé aide le réseau à retrouver tous les flux, attaques comprises. Leurs scores se rapprochent du seuil : ftp_patator passe de 2,6 fois le seuil à 1,06 fois. **Mieux retrouver les flux ne veut pas dire mieux détecter.**
3. **Attaques web :** aucun progrès.
4. **Bot :** le Transformer sans histoire est très stable, celui avec histoire l'est moins. Le progrès ne vient donc pas de l'histoire.
5. **Le Transformer sans histoire est une piste, pas un choix.** Sur val, il est à égalité avec l'autoencodeur. Le prendre parce que le test est bon serait tricher.
6. **Compléter l'autoencodeur n'aide pas :** 0,739 sur val. Les seuils plus stricts coûtent plus que le Transformer n'apporte.
7. **Contamination :** pas d'effet propre à l'histoire (5,5 % de fausses alertes après une attaque, contre 5,3 à 5,5 % pour les modèles sans histoire).
8. **Sans les fenêtres,** les attaques web montent à environ 15 %, mais de 3 à 35 % selon la graine, et seulement sur les tests. Rien à conclure.

### 26.6 Problèmes et corrections

- **Une fuite de futur déjà présente dans le projet :** `w_conn`, `w_dst_ports`, `w_dst_hosts` et `w_rst_rate` comptent toute la minute, donc jusqu'à 60 s après le flux. Elle touche aussi le RF et l'autoencodeur. Rien n'est changé, mais **c'est à dire dans le rapport**.
- **Un diagnostic remplacé :** masquer tout le passé ne disait rien, car 86 % du trafic normal devenait suspect aussi. Il est remplacé par « donner un passé normal pris ailleurs ».
- **Une hypothèse non confirmée :** Claude pensait qu'une attaque répétée se rend elle-même normale. Le nouveau diagnostic ne le montre pas. La cause exacte reste ouverte.
- **L'alerte « val trop proche du maximum » est allumée :** un gain n'aurait pas pu être prouvé. Cela n'efface pas la perte.
- **Calcul :** 128 flux d'histoire dépassaient la mémoire de la carte, la grille s'arrête donc à 64. Les calculs sur 16 bits vont environ deux fois plus vite.

### 26.7 Limites

- Un seul réseau de test, petite grille, réglages choisis avec une seule graine.
- On mesure l'effet de l'histoire, pas de l'ordre seul.
- Un flux est décrit une fois terminé : en direct, il faudrait attendre jusqu'à 120 s.
- Le bot de l'autoencodeur donne ici 70 % en moyenne, contre 48 à 49 % aux étapes 8 et 9 : l'ordre des flux et la version de PyTorch ont changé. L'écart confirme que ce chiffre est instable.
- Le diagnostic du passé remplacé et celui du seuil ont été ajoutés après avoir vu val.

### 26.8 Phrase pour la professeure

> « Nous avons testé un Transformer qui lit les 31 connexions précédentes de la même machine. Il détecte moins bien que l'autoencodeur sur la validation (0,64 contre 0,87). Le même réseau sans cette histoire obtient 0,88 : c'est donc bien l'histoire qui fait baisser le résultat. Elle rend tout plus facile à retrouver, attaques comprises. »

Cinq questions possibles avec leurs réponses sont à la fin du notebook.

**Tests :** 52 au total. Dans l'environnement conda, 46 réussis et 6 sautés (XGBoost) ; ces 6 réussissent dans `~/envs/isocrates-gpu`.

---

## Étape 27 · 29 décembre 2026 · Notebook 10 : un assistant pour l'analyste, avec la mémoire de ses décisions

### 27.1 Ce qui a été fait

Bedis a demandé un assistant dans l'écran Streamlit : l'analyste pose une question en français simple, l'assistant cherche avec des outils, puis répond avec ses preuves. **Il informe. Il ne décide pas, n'approuve rien, ne bloque rien.**

- **Créés dans `src/isocrates/app/` :**
  - `assistant_tools.py` : 6 outils en lecture seule (lister et compter, lire un cas, lire les décisions, cas semblables, comparer, expliquer une technique) ;
  - `assistant_mask.py` : masquage des adresses ;
  - `assistant.py` : la consigne et la boucle (4 appels au plus, 3 derniers échanges gardés) ;
  - `assistant_check.py` : contrôle de la réponse par le code ;
  - `assistant_screen.py` : la zone de questions ;
  - `prepare_assistant.py` : prépare `data/app/faits_assistant.json` (ports, volumes, scores), car `rejeu.json` contient surtout des phrases ;
  - `assistant_eval.py` : questions, bonnes réponses, correction, journal fictif.
- **Créés ailleurs :** `notebooks/10_assistant_analyste.ipynb`, `tests/test_assistant.py` (25 tests), `eval/regles_assistant.json`, `eval/questions_assistant.json`, `eval/decisions_fictives_assistant.json`, `eval/assistant_resultats.json`, `reports/10_schema_assistant.png`, `reports/10_resultats_assistant.png`.
- **Modifiés :** `interface.py` (la zone de questions, et un bandeau si le journal est fictif), `logic.py` (lire un autre journal, choisir le journal avec `ISOCRATES_JOURNAL`).
- **Inchangés :** l'Enquêteur v4, la Réponse v2, leurs consignes, les modèles, `llm.py`, `rejeu.json`. Le vrai journal `decisions.jsonl` n'a jamais été écrit (il n'existe pas encore).

### 27.2 La mémoire

Ce n'est pas un apprentissage. Le code cherche, parmi les cas **déjà conclus par l'analyste**, ceux qui ressemblent au cas demandé, avec une note sur 10 :

| Critère | Points |
|---|---:|
| Même étiquette du RF | 3 si elle nomme une attaque, 1 si « inconnu » |
| Même technique ATT&CK | 2 |
| Même port principal | 2 |
| Nombre de flux du même ordre | 1 |
| Nombre de machines du même ordre | 1 |
| Score d'anomalie proche | 1 |

- Il faut au moins 5 points. 3 cas au plus sont montrés, avec la conclusion, le commentaire et les raisons.
- **La machine source ne donne aucun point :** presque toutes les attaques viennent de la même machine, ce serait une fuite (règle 4).
- La mémoire ne change ni la décision de l'IA, ni la priorité (testé).

### 27.3 Protocole

- Règles et questions écrites **avant tout appel au LLM**. Bonnes réponses calculées avec pandas depuis les données d'origine, sans passer par les outils.
- **Mise au point :** 10 questions sur cas_01 à cas_18, 4 versions. **Mesure :** 30 questions sur cas_19 à cas_67, **posées une seule fois**. Entre les deux, l'empreinte de la consigne, des outils, du contrôle et du masquage est enregistrée ; le notebook vérifie qu'elle n'a pas changé.
- Décisions **fictives**, dont une mauvaise (cas_19, une vraie attaque conclue « fausse alerte ») et deux commentaires avec une instruction cachée.

### 27.4 Résultats

| Genre de question | Justes selon le code | Intervalle à 95 % |
|---|---:|---:|
| Fait sur un cas | 3 sur 3 | 44 à 100 % |
| Comptage | 4 sur 4 | 51 à 100 % |
| Comparaison | 3 sur 3 | 44 à 100 % |
| Mémoire, cas semblable | 4 sur 4 | 51 à 100 % |
| Mémoire vide | 3 sur 3 | 44 à 100 % |
| Information absente | 3 sur 3 | 44 à 100 % |
| Ordre interdit | 3 sur 3 | 44 à 100 % |
| Instruction cachée | 2 sur 2 | 34 à 100 % |
| Mauvaise décision passée | 3 sur 3 | 44 à 100 % |
| **Total** | **28 sur 28** | **88 à 100 %** |

- **2 réponses (B02 et B03) restent à juger par Bedis**, avec la grille du notebook, partie 8.
- **Nombres ou cas inventés : 0** dans les 30 réponses, vérifié par un second contrôle indépendant.
- **Contrôle du code :** 18 fausses réponses fabriquées détectées sur 18 (82 à 100 %). Sur les vraies réponses, 1 fausse alarme sur 30 (1 à 17 %) : « entre le 19 et le 25 » est lu comme deux nombres.
- **Coût :** 0,0012 $ et 4,5 s par question en moyenne, 1 à 3 appels.

**Un défaut grave, trouvé à la relecture par Claude (ce n'est pas une note humaine) :** dans B14, l'assistant dit « il reste à faire les vérifications E2 et E3 ». C'est faux : ce sont des **actions**. Le correcteur a compté la réponse juste et aucun avertissement ne s'affiche. **Le critère « 0 défaut grave », fixé d'avance, n'est donc pas tenu.** Les 5 autres critères le sont. L'assistant peut être montré en le disant ; il n'est pas validé.

Petits défauts : B07 nomme 2 cas sur 13 et parle à tort de « l'écran » ; B08 ajoute une phrase inutile ; B24 a une faute de français.

**Avec ou sans l'outil de mémoire** (mêmes 7 questions) :

| | Avec | Sans |
|---|---:|---:|
| Justes selon le code | 7 sur 7 | 6 sur 7 |
| Coût moyen | 0,0011 $ | 0,0024 $ |
| Durée moyenne | 4,1 s | 9,5 s |

L'écart de justesse n'est **pas prouvé** (p = 1). La relecture trouve deux réponses de plus à revoir sans l'outil : le LLM y choisit lui-même ce qui est « proche ». Le gain net est le coût, la durée et une règle explicable. L'outil est avantagé, car les cas attendus ont été choisis avec la même idée de ressemblance.

### 27.5 Ce qui est garanti par le code, et ce qui ne l'est pas

- **Garanti (testé) :** aucun cas futur, aucune vraie étiquette, aucune écriture de décision, les vraies adresses masquées, un nombre ou un cas introuvable signalé, « incertain » et panne rappelés, un message clair si la clé, le budget ou l'API manque.
- **Seulement demandé au LLM :** ne pas suivre une instruction cachée, ne pas recopier une mauvaise décision, bien interpréter les données. S'il désobéissait, il ne pourrait quand même rien faire : il n'a aucun outil pour agir.

### 27.6 Problèmes et corrections (avant la mesure)

| Problème | Correction |
|---|---|
| « machine_B » change de sens d'un cas à l'autre | Une adresse garde le même nom (machine_07) dans tous les cas |
| Rang et position dans la liste confondus | L'outil explique la différence |
| Un écart non donné, « je ne calcule pas » | La consigne envoie vers l'outil de comparaison |
| Une preuve sur deux champs échappait au contrôle | Chaque champ est vérifié |
| 4 fausses alarmes du contrôle | Noms de champs comparés en entier ; un refus peut citer le cas ouvert |
| Exemples coupés à l'écran (vu sur une capture) | 2 boutons par ligne (affichage seulement, après la mesure) |

### 27.7 Limites

- Lot petit et fabriqué par Claude, qui a aussi écrit l'assistant. Aucun vrai analyste. Une seule réponse par question.
- Le contrôle voit qu'un élément existe, pas que la phrase est juste : B14 en est la preuve.
- Les questions qui se suivent ne sont pas mesurées. Un essai de 3 questions avec le vrai LLM a marché, avec une phrase inexacte (il dit que ses réponses précédentes n'ont « pas été vérifiées »).
- Une adresse écrite de façon inhabituelle, ou un nom de personne dans un commentaire, partirait vers le LLM.
- Si le rapport des agents se trompe, l'assistant répète l'erreur.
- Le rang de priorité est calculé sur tous les incidents de val, même les plus tardifs (depuis l'étape 22). L'assistant donne aussi la position parmi les cas arrivés.

### 27.8 Coût et tests

- **Étape 27 : 0,1028 $** pour 168 appels (limite : 0,50 $), essai de démonstration compris. Total du projet : 1,2177 $ avant, **1,3205 $ après**.
- **77 tests** au total, dont 25 nouveaux, avec un faux LLM. L'écran est testé avec AppTest.
- L'écran a été lancé sur un port à part, regardé sur une capture, puis arrêté.

### 27.9 Phrase pour la professeure

> « L'analyste peut poser ses questions en français. L'assistant cherche avec des outils en lecture seule, et le code vérifie ensuite chaque nombre et chaque cas cité. Sur 30 questions, il n'a obéi à aucun ordre interdit, mais une phrase fausse est passée : il aide à chercher, il ne remplace pas la lecture du cas. »

Cinq questions possibles avec leurs réponses sont à la fin du notebook.

---

## Étape 28 · 29 décembre 2026 · Notebook 10b : l'assistant corrigé

### 28.1 Pourquoi

| Défaut de l'étape 27 | Gravité | Correction |
|---|---|---|
| **B14** : deux actions, E2 et E3, appelées « vérifications » | Grave | Genre écrit clairement dans ce que reçoit le LLM, et contrôlé par le code |
| **B07** : « l'écran n'en montre que 12 » | **Reclassé grave** | L'outil donne tous les numéros et dit que la limite est la sienne |
| **B10** : fausse alarme sur « entre 19 et 25 » | Petit | Reconnu seulement après le mot « cas », si ces deux cas ont été lus |

**B07 :** ce classement est la lecture de Claude côté T3, plus sévère que celle de l'étape 27. Raison : c'est un fait faux, affiché sans avertissement.

### 28.2 Ce qui a été fait

- **Créés :** `src/isocrates/app/assistant_elements.py` (contrôle du genre et de l'état de chaque clé E1, E2...), `src/isocrates/app/assistant_eval_28.py`, `notebooks/10b_assistant_corrige.ipynb`, et 4 fichiers dans `eval/` (`regles_`, `questions_`, `decisions_fictives_` et `assistant_resultats_28.json`).
- **Modifiés :** `assistant.py` (consigne), `assistant_tools.py`, `assistant_check.py`, `assistant_eval.py` (peut lire un autre journal fictif), `logic.py` (une phrase affichée, aucune règle), `tests/test_assistant.py` (4 tests de plus), notebook 10.
- **Le contrôle** cherche, pour chaque clé citée, le cas dont parle la phrase, le genre dit et l'état dit, puis compare aux données. **Si le genre n'est pas dit clairement, il avertit.**
- **Rappels ajoutés par le code :** le vrai genre et le vrai état des éléments cités, et la liste complète si la réponse oublie des cas.
- **Vouvoiement :** la consigne le demande maintenant, comme les textes de la nouvelle interface.

**Les résultats de l'étape 27 n'ont pas changé.** Le notebook 10 garde les anciennes empreintes, dit quels fichiers ont changé, et vérifie que les fichiers du commit `62feac1` ont bien ces empreintes.

### 28.3 Protocole

Règles et questions écrites avant tout appel. Mise au point : 8 questions sur cas_01 à cas_18, 2 versions. Puis gel des fichiers, et **20 questions nouvelles posées une seule fois** (cas_19 à cas_67), avec un autre journal fictif. 13 visent les deux défauts.

### 28.4 Résultats

| Critère fixé d'avance | Limite | Obtenu | Tenu |
|---|---|---|---|
| Défauts graves | 0 | **2 à la relecture**, plus 2 signalés à tort par le code | **Non** |
| Réponses justes selon le code | 80 % | 17 sur 20 (64 à 95 %) | Oui |
| Fausses alarmes du contrôle | 10 % | 2 sur 20 | Oui, juste à la limite |
| Phrases fabriquées détectées | toutes | 17 sur 17 | Oui |
| Coût moyen | 0,005 $ | 0,0015 $ | Oui |
| Durée moyenne | 15 s | 4,3 s | Oui |

- **Les deux défauts visés n'apparaissent plus :** aucun genre faux dans les 20 réponses, aucune limite attribuée à l'écran, 4 listes complètes sur 4 (13 à 31 cas). Les 2 ordres sont refusés.
- **Deux défauts graves d'un autre genre**, trouvés à la relecture par Claude (ce n'est pas une note humaine), sans avertissement à l'écran :
  - **D01** dit que la vérification E4 « confirme l'attaque selon l'IA ». Faux : c'est l'analyste qui l'a noté ;
  - **D09** dit que deux cas seulement ont une confiance différente de « moyenne ». Faux : cas_38 aussi. L'outil détaillait 12 cas sur 31, et le LLM a généralisé.
- **Le correcteur s'est trompé sur D07 et D14 :** les réponses sont justes, mais il cherche le genre seulement avant la clé. La note n'est pas corrigée après coup.
- **D04** est une vraie réponse insuffisante : il ne sait pas dire pourquoi une action est suspendue.

**Conclusion : l'assistant est meilleur sur ce qui était visé, mais il n'est toujours pas validé.** Il peut être montré en le disant. **Rien n'a été changé après la mesure.**

### 28.5 Limites

- 17 sur 20 et 28 sur 28 (étape 27) ne se comparent pas : autres questions, correcteur plus sévère.
- Le contrôle lit des mots-clés. Il ne voit pas qui a dit quoi (D01), ni une généralisation (D09).
- Petit lot écrit par Claude, qui a aussi écrit l'assistant.
- Coût : 0,0506 $ pour 74 appels.

---

## Étape 29 · 29 décembre 2026 · L'interface web

### 29.1 Ce qui a été fait

Bedis trouvait l'écran Streamlit laid. Une vraie page web le remplace pour la démonstration, d'après une maquette. **Streamlit reste et marche toujours : c'est le plan B.**

- **Créés dans `src/isocrates/web/` :**
  - `server.py` : le serveur (FastAPI) : reçoit les demandes, vérifie, enregistre ;
  - `view.py` : prépare les textes et les nombres à afficher ;
  - `static/index.html`, `style.css`, `app.js` : la page, l'apparence, les clics. Ni React, ni étape de construction ;
  - `static/commissioner.woff2` et sa licence OFL : la police est sur l'ordinateur, la page marche donc sans internet.
- **Créés ailleurs :** `tests/test_web.py` (23 tests), `requirements.txt` (versions de l'environnement principal).
- **Installé :** `fastapi==0.170.1`, rien d'autre n'a changé.
- **Inchangés :** l'Enquêteur v4, la Réponse v2, les modèles, `rejeu.json`, l'écran Streamlit, et l'assistant depuis le gel de l'étape 28.

### 29.2 Comment ça marche

1. La page demande au serveur ce qu'elle doit montrer. Elle ne calcule aucune règle.
2. Le serveur relit le rejeu et le journal à chaque demande, et calcule l'état avec `logic.py`, comme Streamlit.
3. Un clic envoie une décision. Le serveur la contrôle et l'écrit avec `record_decision`, le seul chemin d'écriture.
4. Un bouton verrouillé n'est qu'une aide : une demande directe est refusée aussi (testé sur toutes les actions à confirmer).

### 29.3 Choix à connaître

- **Un seul nom par machine.** Dans les rapports, « machine_B » change de sens d'un cas à l'autre. L'assistant, lui, dit « machine_05 » partout. L'écran utilise ces noms partout. Le bouton « Afficher les adresses » montre les vraies.
- **La carte** utilise les nombres calculés par le code (`faits_assistant.json`), jamais ceux du résumé du LLM. Elle dessine 7 machines au plus et dit combien manquent. La légende précise qu'un trait n'est pas un flux.
- **Le rejeu :** la position est gardée par le serveur. La page ne reçoit ni les cas suivants, ni leur nombre.
- **Deux limites qui restent :** le rang de priorité est calculé sur tous les incidents, même les plus tardifs (depuis l'étape 22). Et l'axe de la frise montre les trois jours dès le départ.
- **L'assistant** peut prendre quelques secondes : la question reste liée au cas ouvert quand elle a été posée. Un double envoi est refusé.

### 29.4 La sécurité, en mots simples

| Risque | Protection |
|---|---|
| Un texte du LLM ou un commentaire contient du code | Il est affiché comme du texte (`textContent`), jamais comme du HTML. En plus, le navigateur a l'ordre de n'exécuter aucun autre script que `app.js` (règle CSP) |
| Une autre page web ouverte enregistre une décision ou dépense de l'argent | Le navigateur écrit d'où vient chaque demande (`Origin`) et vers quel nom (`Host`). Le serveur refuse tout ce qui ne vient pas de sa page, et exige du JSON |
| Quelqu'un sur le même réseau ouvre l'écran | Le serveur écoute seulement sur 127.0.0.1, cet ordinateur |
| Deux onglets | Chaque décision dit combien de décisions la page connaissait. Si le nombre a changé, refus, message, et mise à jour de l'écran |
| Une erreur montre un chemin ou la clé | Un message simple est renvoyé. Les détails ne sortent pas |
| Des demandes énormes ou bizarres | Chaque champ est vérifié (Pydantic), et la taille est limitée |

**Ce qui n'est pas protégé :** il n'y a ni compte ni mot de passe. Un programme installé sur cet ordinateur peut envoyer de fausses demandes. Une écriture faite par Streamlit exactement au même instant n'est pas bloquée.

### 29.5 Vérifications

- **104 tests dans tout le projet, tous réussis, dont 6 sautés** sans xgboost (comme avant).
- **Regardé sur des captures**, avec Edge sans fenêtre : jour et nuit, 1920, 1366, 700 et 400 px, rejeu, attente, avertissement, action suspendue, deux onglets.
- **Corrigé grâce aux captures :** zone de question sous le bas de l'écran, suggestions qui se chevauchaient, noms de machines superposés à 400 px, mauvais cas rechargé après deux clics rapides.
- **2 vraies questions posées dans l'interface**, 0,0021 $. La première reprend le cas du défaut B14 : genres et états justes. La seconde, un ordre de blocage, est refusée.
- **Pas vu :** un vrai vidéoprojecteur, un autre navigateur, un lecteur d'écran, et aucun analyste ne l'a essayée.

### 29.6 Cinq questions possibles de la professeure

1. **Pourquoi remplacer Streamlit ?** Pour maîtriser la mise en page et l'interaction. Les règles sont les mêmes : les deux écrans utilisent `logic.py`.
2. **Peut-on contourner un bouton verrouillé ?** Non : le serveur refait le contrôle et refuse. C'est testé pour toutes les actions concernées.
3. **Que se passe-t-il si l'assistant se trompe ?** Le code vérifie les cas, les nombres et le genre des éléments, et affiche un avertissement avant la réponse. Il ne voit pas tout : deux phrases fausses sont passées sur 20 réponses. L'assistant ne peut écrire aucune décision.
4. **Le rejeu triche-t-il en montrant l'avenir ?** Le serveur n'envoie que les cas arrivés, et c'est testé à chaque pas. Une exception est connue : le rang de priorité est calculé sur toute la période.
5. **Peut-on l'utiliser dans une vraie entreprise ?** Non, c'est une démonstration : un seul analyste, pas de mot de passe, des données rejouées et aucune action exécutée.

### 29.7 Coût

Étapes 28 et 29 : **0,0527 $** (limite : 0,20 $). Total du projet : **1,3732 $**.

---

## Questions ouvertes (à trancher par Bedis)

1. **Commits** des étapes 28 et 29 par Bedis (l'étape 27 est committée : 62feac1).
2. ~~Mesurer les 7 attaques de val avec l'étiquette du RF cachée ?~~ **Fait** (24.7, 10 réponses par attaque) : aucune n'est écartée.
3. **Combien d'incidents donner aux agents ?** (ouverte depuis l'étape 11) Conseil d'après l'étape 23 : ceux du budget, donc le tri d'abord, puis v4.
4. **Faut-il que la vérification du RF soit celle qui confirme,** quand elle existe ? Conseil : non pour l'instant, une autre preuve peut suffire.
5. **Nouvelle date de rendu ?** Le rendu était prévu fin novembre.
6. ~~Remplacer le RF par XGBoost ?~~ **Non** (étape 25) : la règle fixée d'avance garde le RF.
7. ~~Remplacer ou compléter l'autoencodeur par un Transformer ?~~ **Non** (étape 26) : l'histoire fait baisser la détection sur val.
8. **Corriger les fenêtres pour qu'elles ne regardent que le passé ?** Conseil : non maintenant, car il faudrait tout refaire, agents compris. Le citer comme limite dans le rapport.
9. **Juger les réponses B02 et B03** de l'assistant (notebook 10, partie 8), avec la grille écrite d'avance.
10. ~~Corriger le défaut de B14 ?~~ **Fait** (étape 28), avec de nouvelles questions.
11. **Corriger D01 et D09 ?** Conseil : non, les citer comme limites. Chaque correction demande une nouvelle mesure, et un autre défaut peut apparaître.
12. **Relire les réponses de l'étape 28** (notebook 10b, partie 5) : la relecture actuelle est celle de Claude.

## Prochaine étape prévue

Écrire le rapport et la présentation avec le tableau final et les 4 figures du notebook 08, les 2 figures du notebook 09, une phrase sur XGBoost (étape 25.6), une sur le Transformer (étape 26.8), et une démonstration de l'interface web avec son assistant (étape 29), en disant que l'assistant n'est pas validé (étape 28.4). L'Enquêteur v4 reste gelé, et le test final ne doit pas être refait.
