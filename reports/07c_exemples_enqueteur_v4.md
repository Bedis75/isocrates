# Deux enquêtes complètes de l'Enquêteur v4 (val, étiquette du RF cachée)

## incident_17 · vérité (jamais montrée au LLM) : {'benign': 1}

**Incident masqué reçu au départ :**
```json
{
 "incident": "incident_17",
 "machine_source": "machine_A",
 "zone_source": "interne",
 "duree_s": 0.0,
 "nb_flux_en_alerte": 1,
 "nb_machines_contactees": 1,
 "machines_les_plus_contactees": [
  {
   "machine": "machine_B",
   "zone": "interne",
   "nb_flux": 1
  }
 ],
 "nb_ports_contactes": 1,
 "ports_les_plus_contactes": [
  {
   "port": 53,
   "nb_flux": 1
  }
 ],
 "protocoles": {
  "UDP": 1
 },
 "score_anomalie": {
  "max": 0.202,
  "moyen": 0.202,
  "seuil_alerte": 0.182
 },
 "maximum_par_minute_de_la_source": {
  "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. Un poste ordinaire contacte souvent des dizaines de machines par minute.",
  "connexions": 107.0,
  "ports_differents": 4.0,
  "machines_differentes": 16.0,
  "part_RST": 0.0
 },
 "indice_random_forest": {
  "etiquette_majoritaire": "inconnu",
  "part_pct": 100.0,
  "sens": "Le Random Forest n'a reconnu aucune attaque connue ; seul le détecteur d'anomalies a réagi.",
  "avertissement": "Indice non vérifié, à confronter aux autres faits."
 }
}
```

**Tour 1, résumé de réflexion (API) :** I'm looking at a single flow: UDP traffic on port 53 (DNS) from one internal machine to another, lasting zero duration. Its score of 0.202 is just above the 0.182 threshold. The source hit 107 connections in a minute across 16 machines, which is high, though the note says normal workstations reach dozens per minute, so I'm weighing whether that's actually a concern.

I'm weighing whether a DNS response that's much larger than the request could signal amplification, since a single flow from an internal server would show the byte counts. The 107 connections per minute is still the one mild concern, though the note puts normal activity in the dozens, so I'm not sure it's enough on its own to call for another tool.

I'm going to check the flow itself: the next question is whether the bytes in this one DNS flow look like amplification, since a large response to a small request would change the picture. I'll pull a single flow to see those byte counts.

**Outil :** `get_flows({"incident_id": "incident_17", "n": 1})`
```json
{
 "incident": "incident_17",
 "nb_flux_total": 1,
 "flux": [
  {
   "temps_s": 0.0,
   "destination": "machine_B",
   "zone": "interne",
   "port": 53,
   "protocole": "UDP",
   "duree_flux_s": 2.01,
   "paquets_envoyes": 6.0,
   "paquets_recus": 2.0,
   "octets_envoyes": 240.0,
   "octets_recus": 270.0,
   "plus_longue_pause_s": 1.0,
   "paquets_RST": 0.0,
   "connexions_par_minute": 107.0,
   "ports_differents_par_minute": 4.0,
   "machines_differentes_par_minute": 16.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.202
  }
 ]
}
```

**Tour 2, résumé de réflexion (API) :** I'm checking the DNS traffic to the internal machine: the response is only slightly bigger than the request, so there's no amplification. The flow shows no resets and no scanning pattern, and the per-minute peak is high but within the range the note calls normal, so I'm leaning toward a false alarm with moderate confidence.

**Décision :**
```json
{
 "decision": "fausse_alerte",
 "confiance": "moyenne",
 "preuves": [
  "Unique flux en alerte : UDP port 53 (DNS) de machine_A vers machine_B, zone interne, durée 2.01 s.",
  "Réponse proportionnée : 240 octets envoyés et 270 octets reçus, sans amplification de type réponse énorme.",
  "Aucun RST (part_RST_par_minute 0.0) et une seule destination en alerte : pas de balayage ni de série de tentatives.",
  "Score d'anomalie 0.202 seulement au-dessus du seuil 0.182 ; le Random Forest n'a reconnu aucune attaque (inconnu, 100.0 %)."
 ],
 "manque": "Historique de machine_A sur plusieurs jours pour confirmer que 107 connexions par minute à 16 machines et 4 ports sont habituelles, et les journaux du résolveur DNS machine_B pour vérifier que ces requêtes sont légitimes.",
 "chiffres_non_verifies": []
}
```

## incident_42 · vérité (jamais montrée au LLM) : {'heartbleed': 2}

**Incident masqué reçu au départ :**
```json
{
 "incident": "incident_42",
 "machine_source": "machine_A",
 "zone_source": "interne",
 "duree_s": 120.254,
 "nb_flux_en_alerte": 2,
 "nb_machines_contactees": 1,
 "machines_les_plus_contactees": [
  {
   "machine": "machine_B",
   "zone": "interne",
   "nb_flux": 2
  }
 ],
 "nb_ports_contactes": 1,
 "ports_les_plus_contactes": [
  {
   "port": 444,
   "nb_flux": 2
  }
 ],
 "protocoles": {
  "TCP": 2
 },
 "score_anomalie": {
  "max": 0.88,
  "moyen": 0.843,
  "seuil_alerte": 0.182
 },
 "maximum_par_minute_de_la_source": {
  "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. Un poste ordinaire contacte souvent des dizaines de machines par minute.",
  "connexions": 1.0,
  "ports_differents": 1.0,
  "machines_differentes": 1.0,
  "part_RST": 0.0
 },
 "indice_random_forest": {
  "etiquette_majoritaire": "inconnu",
  "part_pct": 100.0,
  "sens": "Le Random Forest n'a reconnu aucune attaque connue ; seul le détecteur d'anomalies a réagi.",
  "avertissement": "Indice non vérifié, à confronter aux autres faits."
 }
}
```

**Tour 1, résumé de réflexion (API) :** I'm weighing the scoring: two flows over 120 seconds from one internal machine on an unusual port, with a score of 0.88 against a 0.182 threshold, while the random forest is undecided. The pattern looks more like a single service than a scan, so I'm unsure whether there's a clear attack signal yet and whether I should call a tool to check.

I'm checking whether the byte volume in these two flows is lopsided, since a large response to a small request could change how I read this. Two flows is too few for a broader comparison, so I'll pull them directly with get_flows.

**Outil :** `get_flows({"incident_id": "incident_42", "n": 2})`
```json
{
 "incident": "incident_42",
 "nb_flux_total": 2,
 "flux": [
  {
   "temps_s": 0.0,
   "destination": "machine_B",
   "zone": "interne",
   "port": 444,
   "protocole": "TCP",
   "duree_flux_s": 119.258,
   "paquets_envoyes": 2801.0,
   "paquets_recus": 2068.0,
   "octets_envoyes": 15066.0,
   "octets_recus": 7818181.0,
   "plus_longue_pause_s": 1.995,
   "paquets_RST": 0.0,
   "connexions_par_minute": 1.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.806
  },
  {
   "temps_s": 120.254,
   "destination": "machine_B",
   "zone": "interne",
   "port": 444,
   "protocole": "TCP",
   "duree_flux_s": 119.3,
   "paquets_envoyes": 2804.0,
   "paquets_recus": 2029.0,
   "octets_envoyes": 7920.0,
   "octets_recus": 7884419.0,
   "plus_longue_pause_s": 0.996,
   "paquets_RST": 0.0,
   "connexions_par_minute": 1.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.88
  }
 ]
}
```

**Tour 2, résumé de réflexion (API) :** I'm comparing the traffic: machine_A sends about 15 KB and 8 KB but gets back roughly 7.8 MB each time, a ratio near 500 to 1. That fits the sign about a huge response from an internal server to a small request. The connections are also held open for 119 seconds each, but there's only one connection, so I'm asking whether these are two separate signs.

I'm weighing whether the lopsided transfer, roughly 7.8 MB back for every small request, is just a normal download pattern from an internal file server on port 444, or an unexplained sign of attack. The download explanation fits the byte asymmetry, and there are only two flows, so there's no series to lean on. That leaves me torn between a false alarm and an uncertain verdict.

I'm leaning toward "incertain" since the amplification ratio of about 520 to 1 matches the listed sign, and misclassifying a real attack as a false alarm is the worse mistake. My confidence is moderate. The evidence is two flows to an internal machine on port 444, with about 7.8 MB returned for roughly 15 KB sent in one and about 7.9 MB for 7.9 KB in the other, over 119 seconds. I still lack the identity of that machine, what service runs on port 444, and whether machine_A has used that port before.

**Décision :**
```json
{
 "decision": "incertain",
 "confiance": "moyenne",
 "preuves": [
  "Le serveur interne machine_B renvoie 7818181 octets pour 15066 octets envoyés par machine_A sur le flux 1, puis 7884419 octets pour 7920 octets sur le flux 2 : c'est la réponse énorme à une petite demande.",
  "Les deux flux durent 119.258 s et 119.3 s vers machine_B, port 444, avec 2801 et 2804 paquets envoyés : connexions longues et volumineuses.",
  "Seulement 2 flux, 1 machine contactée et 1 port (444) sur toute la durée : ni balayage ni série de tentatives.",
  "Le Random Forest ne nomme aucune attaque connue (inconnu, 100.0 %) et le score maximal est 0.88 pour un seuil de 0.182."
 ],
 "manque": "Il faut savoir quel service écoute sur machine_B port 444 et si machine_A y accède normalement (téléchargement légitime ou non), ainsi que l'historique de machine_A sur ce port. Un journal de transfert confirmant un téléchargement attendu permettrait de conclure à une fausse alerte.",
 "chiffres_non_verifies": []
}
```
