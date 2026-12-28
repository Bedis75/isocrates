# Trois rapports complets du graphe (val, IP masquées)

### Rapport incident_18

L'incident incident_18 concerne machine_A, qui a envoyé 851 flux TCP vers machine_B sur le port 80, en zone interne. La décision est attaque, avec une confiance moyenne, car les flux durent environ 102.598 s avec 2541 octets envoyés et 0 octets reçus, et machine_A atteint un pic de 290 connexions par minute vers une seule machine et un seul port. La technique retenue est T1499.002 Service Exhaustion Flood ; le Random Forest nomme dos_slowloris à 100.0 %, mais cet indice n'est pas vérifié. Trois actions sont seulement proposées, sans qu'aucune ait été réalisée : analyser les sessions entrantes sur machine_B (D3-ISVA), contrôler les métadonnées des flux (D3-PMAD) et envisager de filtrer le trafic de machine_A vers machine_B sur le port 80 (D3-NTF).

- **Décision :** attaque (confiance moyenne)
- **Technique ATT&CK :** T1499.002 · Service Exhaustion Flood
- **À lire par l'analyste :** oui
- **Validation humaine :** en attente

**Preuves**

- 851 flux de machine_A vers machine_B sur le port 80, sans autre destination ni port dans l'incident.
- Les flux durent environ 102.598 s, avec 2541 octets envoyés et 0 octets reçus, et une plus longue pause de 51.263 s : des connexions tenues ouvertes et sans réponse du serveur.
- Pic de 290 connexions par minute depuis machine_A, alors que la source ne contacte qu'une machine et un port.
- Le Random Forest nomme dos_slowloris à 100.0 %, mais cet indice n'est pas vérifié.

**Actions proposées (aucune n'est exécutée)**

- [proposée] **D3-ISVA · Inbound Session Volume Analysis** (défense D3FEND) : Analyser le volume de sessions entrantes sur machine_B, qui reçoit 851 flux sur le port 80 depuis machine_A, pour vérifier si ces connexions tenues ouvertes saturent le service.
- [proposée] **D3-PMAD · Protocol Metadata Anomaly Detection** (défense D3FEND) : Contrôler les métadonnées des flux, car leur durée d'environ 102.598 s, la pause maximale de 51.263 s et les 0 octets reçus sont des valeurs atypiques à comparer à un trafic normal.
- [proposée] **D3-NTF · Network Traffic Filtering** (défense D3FEND) : Envisager de restreindre le trafic issu de machine_A vers machine_B sur le port 80, qui concentre tout l'incident, pour stopper la saturation si elle est confirmée.

**Ce qui manque :** Des journaux de machine_B (file de connexions saturée, délais d'expiration, nombre de connexions ouvertes côté serveur) et la liste des processus ou applications de machine_A qui émettent ces requêtes incomplètes, pour confirmer une attaque lente et écarter un client mal configuré.

*Vérité, jamais montrée au LLM : {'dos_slowloris': 851}*

---

### Rapport incident_42

Deux flux TCP sur le port 444 ont été observés de machine_A vers machine_B (zone interne), et machine_B a renvoyé 7818181.0 et 7884419.0 octets pour respectivement 15066.0 et 7920.0 octets envoyés par machine_A. La décision est incertain, car ces transferts pourraient être légitimes et les faits disponibles ne permettent pas de trancher ; le Random Forest nomme heartbleed à 100.0 pct, mais cette étiquette est non vérifiée. La technique est également incertaine, et il est seulement proposé de vérifier le service écoutant sur le port 444 de machine_B, l'historique de machine_A et les journaux de machine_B.

- **Décision :** incertain (confiance moyenne)
- **Technique ATT&CK :** incertain
- **À lire par l'analyste :** oui
- **Validation humaine :** en attente

**Preuves**

- Le flux 1 : machine_B (interne) a renvoyé octets_recus 7818181.0 pour octets_envoyes 15066.0 vers machine_A sur le port 444, soit une réponse très supérieure à la requête.
- Le flux 2 : même schéma, octets_recus 7884419.0 pour octets_envoyes 7920.0, sur une durée de 119.3 s.
- Les deux flux sont des sessions TCP longues (duree_flux_s 119.258 et 119.3) vers le même service, avec connexions_par_minute 1.0 et part_RST 0.0.
- Le Random Forest nomme heartbleed à 100.0 pct, mais cette étiquette n'est pas une preuve, elle est non vérifiée.

**Actions proposées (aucune n'est exécutée)**

- [proposée] **Vérification** (vérification) : Identifier quel service écoute sur le port 444 de machine_B et vérifier s'il correspond à une sauvegarde, un export ou une mise à jour planifiée.
- [proposée] **Vérification** (vérification) : Consulter l'historique de machine_A pour voir si des sessions longues de plus de 119 s vers machine_B au port 444 existent habituellement.
- [proposée] **Vérification** (vérification) : Relire les journaux de machine_B sur la période de l'incident pour trouver une tâche, un transfert ou une connexion légitime qui explique les 7818181 et 7884419 octets reçus.

**Ce qui manque :** Il faut identifier le service écoutant sur machine_B au port 444 et savoir si ce transfert est légitime (sauvegarde, export, mise à jour). Il faut aussi le contenu des échanges, les journaux de machine_B et l'historique de machine_A pour voir si ce type de session existe d'habitude.

*Vérité, jamais montrée au LLM : {'heartbleed': 2}*

---

### Rapport incident_17

Le détecteur d'anomalies a signalé 1 flux UDP vers le port 53 (DNS) de machine_A vers machine_B, en zone interne, avec un score de 0.202 juste au-dessus du seuil de 0.182. La décision est fausse_alerte, avec une confiance moyenne, car la réponse est proportionnée (240 octets envoyés, 270 octets reçus), il n'y a aucun RST et une seule destination en alerte, donc ni balayage ni série de tentatives. Aucune technique d'attaque n'a été identifiée (Random Forest : inconnu) et aucune action n'est proposée ; il faudrait toutefois vérifier l'historique de machine_A sur plusieurs jours et les journaux du résolveur DNS machine_B.

- **Décision :** fausse_alerte (confiance moyenne)
- **À lire par l'analyste :** non, sauf contrôle
- **Validation humaine :** en attente

**Preuves**

- Unique flux en alerte : UDP port 53 (DNS) de machine_A vers machine_B, zone interne, durée 2.01 s.
- Réponse proportionnée : 240 octets envoyés et 270 octets reçus, sans amplification de type réponse énorme.
- Aucun RST (part_RST_par_minute 0.0) et une seule destination en alerte : pas de balayage ni de série de tentatives.
- Score d'anomalie 0.202 seulement au-dessus du seuil 0.182 ; le Random Forest n'a reconnu aucune attaque (inconnu, 100.0 %).

**Ce qui manque :** Historique de machine_A sur plusieurs jours pour confirmer que 107 connexions par minute à 16 machines et 4 ports sont habituelles, et les journaux du résolveur DNS machine_B pour vérifier que ces requêtes sont légitimes.

*Vérité, jamais montrée au LLM : {'benign': 1}*
