# Trois rapports complets avec l'agent Réponse v2 (val, IP masquées)

### Rapport incident_42

Dans l'incident_42, machine_A a ouvert 2 flux TCP vers 1 seule machine, machine_B (zone interne), sur le port 444, pendant 120.254 s. La machine_B a renvoyé 7818181.0 octets pour 15066.0 octets envoyés sur le premier flux, et 7884419.0 octets pour 7920.0 octets envoyés sur le second. La décision est incertaine, avec une confiance moyenne : ces sessions longues et asymétriques pourraient être légitimes (sauvegarde, export ou mise à jour) ou malveillantes, et les faits disponibles ne permettent pas de trancher. La technique est incertaine ; le Random Forest propose heartbleed à 100.0 pct, mais cette étiquette n'est pas vérifiée et n'est pas une preuve. Il est proposé d'identifier le service écoutant sur machine_B au port 444, de relire les journaux de machine_B et l'historique de machine_A, et de contrôler la version d'OpenSSL et le correctif Heartbleed sur machine_B.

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
- [proposée] **Vérification (piste du RF, non confirmée)** (vérification) : Le RF nomme heartbleed, sans confirmation. Pour tester cette piste : contrôler la version d'OpenSSL du serveur visé, et si le correctif de la faille Heartbleed est installé.

**Ce qui manque :** Il faut identifier le service écoutant sur machine_B au port 444 et savoir si ce transfert est légitime (sauvegarde, export, mise à jour). Il faut aussi le contenu des échanges, les journaux de machine_B et l'historique de machine_A pour voir si ce type de session existe d'habitude.

*Vérité, jamais montrée au LLM : {'heartbleed': 2}*

---

### Rapport incident_02

machine_A (zone interne) a ouvert 5 flux TCP vers machine_B (zone externe) sur le port 8080, sur une durée totale de 503.91 s. La décision est incertaine, avec une confiance moyenne : le score d'anomalie maximal est de 1.216 pour un seuil de 0.182, mais le Random Forest ne reconnaît aucune attaque connue (étiquette inconnu, 100.0 pct) et l'on ne sait pas si ces connexions longues et périodiques sont habituelles. La technique évoquée est T1071.001 (Web Protocols). Sont seulement proposées : vérifier quel processus de machine_A ouvre ces connexions, consulter les journaux DNS ou proxy, et comparer ces métadonnées à la référence habituelle de machine_A.

- **Décision :** incertain (confiance moyenne)
- **Technique ATT&CK :** T1071.001 · Web Protocols
- **À lire par l'analyste :** oui
- **Validation humaine :** en attente

**Preuves**

- Les 5 flux vont tous vers machine_B (zone externe) sur le port 8080, à des instants régulièrement espacés : 0.0, 120.016, 244.74, 377.396, 503.91 s.
- Chaque flux dure entre 104.319 et 119.692 s, alors que la durée médiane normale est de 0.066 s, avec des pauses allant jusqu'à 21.135 s.
- Les flux envoient une médiane de 51.0 paquets contre 2.0 en normal, mais seulement 8.0 octets envoyés en médiane contre 88.0 en normal, donc pas d'envoi massif vers l'extérieur.
- Le score d'anomalie maximal est de 1.216 pour un seuil de 0.182, et le Random Forest ne reconnaît aucune attaque connue (étiquette 'inconnu', 100.0 pct).

**Actions proposées (aucune n'est exécutée)**

- [proposée] **Vérification** (vérification) : Vérifier sur machine_A quel processus ouvre les connexions TCP vers machine_B sur le port 8080 et s'il correspond à un service applicatif, de supervision ou de mise à jour connu.
- [proposée] **Vérification** (vérification) : Consulter les journaux DNS ou proxy pour identifier le nom de machine_B et savoir si ces connexions longues et périodiques existent aussi dans les jours précédents.
- [proposée] **D3-PMAD · Protocol Metadata Anomaly Detection** (défense D3FEND) : Comparer les métadonnées de ces 5 flux (durée de 104.319 à 119.692 s, 51.0 paquets envoyés en médiane contre 2.0 en normal) à la référence habituelle de machine_A pour voir si ce profil est réellement hors norme.

**Ce qui manque :** Il faut savoir si machine_A a l'habitude de garder des connexions longues et périodiques vers machine_B sur le port 8080 (service applicatif, supervision, mise à jour), et identifier le processus qui ouvre ces connexions sur machine_A. Des journaux DNS ou proxy montrant le nom de machine_B, et le contenu de ses réponses (la machine_B a renvoyé jusqu'à 4689.0 octets pour 8.0 octets envoyés), permettraient de trancher entre balise de commande et service légitime.

*Vérité, jamais montrée au LLM : {'benign': 5}*

---

### Rapport incident_35

machine_A, en zone interne, a envoyé 23848 flux TCP vers machine_B sur le port 80 en 151.804 s, sans aucun RST. La décision est une attaque, avec une confiance moyenne, car machine_A a fait 10112.0 connexions par minute vers une seule destination et un seul port, et machine_B a renvoyé 11595.0 octets_recus pour 350.0 octets_envoyes dans le premier flux. La technique retenue est T1499.002 Service Exhaustion Flood ; le Random Forest propose dos_hulk, mais ce nom n'est pas vérifié. Les actions suivantes sont seulement proposées : filtrer le trafic de machine_A vers machine_B sur le port 80 (D3-NTF), analyser les sessions entrantes (D3-ISVA) et profiler les charges utiles de machine_B (D3-CSPP).

- **Décision :** attaque (confiance moyenne)
- **Technique ATT&CK :** T1499.002 · Service Exhaustion Flood
- **À lire par l'analyste :** oui
- **Validation humaine :** en attente

**Preuves**

- Saturation d'un service : 10112.0 connexions par minute de machine_A vers machine_B, port 80, avec 1 seule destination et 1 seul port sur la minute la plus chargée
- Réponse disproportionnée d'un serveur interne : machine_B renvoie 11595.0 octets_recus pour 350.0 octets_envoyes dans le premier flux, soit une réponse très supérieure à la requête
- Volume anormal sur la durée : 23848 flux en 151.804 s, tous vers machine_B port 80, sans RST (part_RST 0.0)

**Actions proposées (aucune n'est exécutée)**

- [proposée] **D3-NTF · Network Traffic Filtering** (défense D3FEND) : Restreindre le trafic sortant de machine_A vers machine_B sur le port 80 pour stopper l'envoi de 10112.0 connexions par minute vers ce service, en attendant la suite de l'analyse.
- [proposée] **D3-ISVA · Inbound Session Volume Analysis** (défense D3FEND) : Analyser le volume de sessions entrantes sur machine_B port 80 pour confirmer la saturation, avec 23848 flux en 151.804 s, tous issus de machine_A.
- [proposée] **D3-CSPP · Client-server Payload Profiling** (défense D3FEND) : Comparer les charges utiles requête/réponse de machine_B à son profil habituel, car elle renvoie 11595.0 octets_recus pour 350.0 octets_envoyes dans le premier flux.
- [proposée] **Vérification (piste du RF, non confirmée)** (vérification) : Le RF nomme dos_hulk, sans confirmation. Pour tester cette piste : regarder, dans les journaux du serveur web visé, si machine_A envoie en rafale des requêtes dont l'adresse de page et le navigateur annoncé (User-Agent) changent sans cesse.

**Ce qui manque :** Le trafic normal de machine_A vers machine_B sur le port 80 et l'état de machine_B pendant la fenêtre (charge CPU, file d'attente, erreurs HTTP) permettraient de confirmer la saturation. Il faudrait aussi savoir quel processus de machine_A génère ces connexions, pour écarter un test de charge ou une supervision légitime.

*Vérité, jamais montrée au LLM : {'dos_hulk': 23848}*
