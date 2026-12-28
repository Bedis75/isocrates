# Trois enquêtes complètes de l'agent (val, version 3)

## incident_09 · vérité (jamais montrée au LLM) : {'benign': 2}

**Appel :** `get_incident({"incident_id": "incident_09"})`
```json
{
 "incident": "incident_09",
 "machine_source": "machine_A",
 "zone_source": "interne",
 "duree_s": 0.05,
 "nb_flux_en_alerte": 2,
 "nb_machines_contactees": 2,
 "machines_les_plus_contactees": [
  {
   "machine": "machine_B",
   "zone": "externe",
   "nb_flux": 1
  },
  {
   "machine": "machine_C",
   "zone": "externe",
   "nb_flux": 1
  }
 ],
 "nb_ports_contactes": 1,
 "ports_les_plus_contactes": [
  {
   "port": 80,
   "nb_flux": 2
  }
 ],
 "protocoles": {
  "TCP": 2
 },
 "score_anomalie": {
  "max": 0.295,
  "moyen": 0.27,
  "seuil_alerte": 0.182
 },
 "maximum_par_minute_de_la_source": {
  "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. Un poste ordinaire contacte souvent des dizaines de machines par minute.",
  "connexions": 191.0,
  "ports_differents": 4.0,
  "machines_differentes": 42.0,
  "part_RST": 0.005
 },
 "indice_random_forest": {
  "etiquette_majoritaire": "inconnu",
  "part_pct": 100.0,
  "sens": "Le Random Forest n'a reconnu aucune attaque connue ; seul le détecteur d'anomalies a réagi.",
  "avertissement": "Indice non vérifié, à confronter aux autres faits."
 }
}
```
**Appel :** `compare_to_normal({"incident_id": "incident_09"})`
```json
{
 "incident": "incident_09",
 "flux_compares_aux_flux_normaux": [
  {
   "mesure": "duree_flux_s",
   "mediane_incident": 2.035,
   "mediane_normale": 0.066,
   "normaux_plus_petits_pct": 70.9,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 29.1
  },
  {
   "mesure": "paquets_envoyes",
   "mediane_incident": 2.0,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 17.7,
   "normaux_egaux_pct": 40.8,
   "normaux_plus_grands_pct": 41.5
  },
  {
   "mesure": "paquets_recus",
   "mediane_incident": 0.5,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 1.2,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 98.8
  },
  {
   "mesure": "octets_envoyes",
   "mediane_incident": 0.0,
   "mediane_normale": 88.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 3.7,
   "normaux_plus_grands_pct": 96.3
  },
  {
   "mesure": "octets_recus",
   "mediane_incident": 0.0,
   "mediane_normale": 220.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 5.2,
   "normaux_plus_grands_pct": 94.8
  },
  {
   "mesure": "plus_longue_pause_s",
   "mediane_incident": 2.035,
   "mediane_normale": 0.055,
   "normaux_plus_petits_pct": 71.8,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 28.2
  },
  {
   "mesure": "paquets_RST",
   "mediane_incident": 0.5,
   "mediane_normale": 0.0,
   "normaux_plus_petits_pct": 98.5,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 1.5
  },
  {
   "mesure": "connexions_par_minute",
   "mediane_incident": 191.0,
   "mediane_normale": 249.0,
   "normaux_plus_petits_pct": 40.2,
   "normaux_egaux_pct": 0.2,
   "normaux_plus_grands_pct": 59.6
  },
  {
   "mesure": "ports_differents_par_minute",
   "mediane_incident": 4.0,
   "mediane_normale": 4.0,
   "normaux_plus_petits_pct": 46.9,
   "normaux_egaux_pct": 22.4,
   "normaux_plus_grands_pct": 30.8
  },
  {
   "mesure": "machines_differentes_par_minute",
   "mediane_incident": 42.0,
   "mediane_normale": 35.0,
   "normaux_plus_petits_pct": 54.0,
   "normaux_egaux_pct": 0.8,
   "normaux_plus_grands_pct": 45.1
  },
  {
   "mesure": "part_RST_par_minute",
   "mediane_incident": 0.005,
   "mediane_normale": 0.001,
   "normaux_plus_petits_pct": 64.1,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 35.9
  },
  {
   "mesure": "score_anomalie",
   "mediane_incident": 0.27,
   "mediane_normale": 0.004,
   "normaux_plus_petits_pct": 99.3,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 0.7
  }
 ],
 "incident_compare_aux_fausses_alertes_passees": [
  {
   "mesure": "nb_flux",
   "valeur_incident": 2.0,
   "mediane_fausses_alertes": 2.0,
   "fausses_alertes_plus_petites_pct": 44.0,
   "fausses_alertes_egales_pct": 13.2,
   "fausses_alertes_plus_grandes_pct": 42.8
  },
  {
   "mesure": "duree_s",
   "valeur_incident": 0.05,
   "mediane_fausses_alertes": 2.014,
   "fausses_alertes_plus_petites_pct": 46.7,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 53.3
  },
  {
   "mesure": "nb_ports",
   "valeur_incident": 1.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 0.0,
   "fausses_alertes_egales_pct": 53.7,
   "fausses_alertes_plus_grandes_pct": 46.3
  },
  {
   "mesure": "nb_machines",
   "valeur_incident": 2.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 54.8,
   "fausses_alertes_egales_pct": 13.7,
   "fausses_alertes_plus_grandes_pct": 31.5
  },
  {
   "mesure": "score_max",
   "valeur_incident": 0.295,
   "mediane_fausses_alertes": 0.435,
   "fausses_alertes_plus_petites_pct": 25.8,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 74.2
  }
 ],
 "nb_fausses_alertes_de_reference": 1091,
 "attention": "Les flux d'un incident ont été choisis parce qu'ils semblaient anormaux. Des valeurs rares y sont donc attendues, même pour une fausse alerte. La comparaison aux fausses alertes passées est plus parlante."
}
```
**Appel :** `get_flows({"incident_id": "incident_09", "n": 10})`
```json
{
 "incident": "incident_09",
 "nb_flux_total": 2,
 "flux": [
  {
   "temps_s": 0.0,
   "destination": "machine_B",
   "zone": "externe",
   "port": 80,
   "protocole": "TCP",
   "duree_flux_s": 3.06,
   "paquets_envoyes": 2.0,
   "paquets_recus": 1.0,
   "octets_envoyes": 0.0,
   "octets_recus": 0.0,
   "plus_longue_pause_s": 3.06,
   "paquets_RST": 1.0,
   "connexions_par_minute": 191.0,
   "ports_differents_par_minute": 4.0,
   "machines_differentes_par_minute": 42.0,
   "part_RST_par_minute": 0.005,
   "score_anomalie": 0.295
  },
  {
   "temps_s": 0.05,
   "destination": "machine_C",
   "zone": "externe",
   "port": 80,
   "protocole": "TCP",
   "duree_flux_s": 1.009,
   "paquets_envoyes": 2.0,
   "paquets_recus": 0.0,
   "octets_envoyes": 0.0,
   "octets_recus": 0.0,
   "plus_longue_pause_s": 1.009,
   "paquets_RST": 0.0,
   "connexions_par_minute": 191.0,
   "ports_differents_par_minute": 4.0,
   "machines_differentes_par_minute": 42.0,
   "part_RST_par_minute": 0.005,
   "score_anomalie": 0.246
  }
 ]
}
```
**Décision :**
```json
{
 "decision": "fausse_alerte",
 "confiance": "moyenne",
 "preuves": [
  "Seulement 2 flux, vers 2 machines externes (machine_B, machine_C), tous deux sur le port 80 : pas de balayage de ports ou de machines.",
  "Aucun octet échangé (octets_envoyes 0.0, octets_recus 0.0) : pas d'envoi de données ni de réponse anormalement grosse.",
  "La source machine_A a 191 connexions et 42 machines différentes dans sa minute la plus chargée, ce qui correspond à une activité de poste ordinaire ; sa médiane normale est de 249 connexions par minute.",
  "Score d'anomalie max 0.295, sous la médiane des fausses alertes passées (0.435) ; durée 0.05 s contre une médiane de 2.014 s pour les fausses alertes."
 ],
 "manque": "Historique de machine_A sur plusieurs heures : si les échecs vers machine_B et machine_C se répètent ou si d'autres connexions silencieuses apparaissent vers d'autres hôtes, cela pourrait révéler un contact régulier vers l'extérieur. Il faudrait aussi savoir si machine_B et machine_C sont des sites connus et attendus pour ce poste.",
 "chiffres_non_verifies": [],
 "tours": 2
}
```

## incident_11 · vérité (jamais montrée au LLM) : {'benign': 14}

**Appel :** `get_incident({"incident_id": "incident_11"})`
```json
{
 "incident": "incident_11",
 "machine_source": "machine_A",
 "zone_source": "interne",
 "duree_s": 562.732,
 "nb_flux_en_alerte": 14,
 "nb_machines_contactees": 7,
 "machines_les_plus_contactees": [
  {
   "machine": "machine_B",
   "zone": "interne",
   "nb_flux": 6
  },
  {
   "machine": "machine_C",
   "zone": "interne",
   "nb_flux": 3
  },
  {
   "machine": "machine_D",
   "zone": "externe",
   "nb_flux": 1
  },
  {
   "machine": "machine_E",
   "zone": "externe",
   "nb_flux": 1
  },
  {
   "machine": "machine_F",
   "zone": "externe",
   "nb_flux": 1
  }
 ],
 "nb_ports_contactes": 8,
 "ports_les_plus_contactes": [
  {
   "port": 443,
   "nb_flux": 4
  },
  {
   "port": 22,
   "nb_flux": 4
  },
  {
   "port": 80,
   "nb_flux": 1
  },
  {
   "port": 135,
   "nb_flux": 1
  },
  {
   "port": 49666,
   "nb_flux": 1
  }
 ],
 "protocoles": {
  "TCP": 14
 },
 "score_anomalie": {
  "max": 0.929,
  "moyen": 0.486,
  "seuil_alerte": 0.182
 },
 "maximum_par_minute_de_la_source": {
  "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. Un poste ordinaire contacte souvent des dizaines de machines par minute.",
  "connexions": 139.0,
  "ports_differents": 5.0,
  "machines_differentes": 22.0,
  "part_RST": 0.522
 },
 "indice_random_forest": {
  "etiquette_majoritaire": "inconnu",
  "part_pct": 100.0,
  "sens": "Le Random Forest n'a reconnu aucune attaque connue ; seul le détecteur d'anomalies a réagi.",
  "avertissement": "Indice non vérifié, à confronter aux autres faits."
 }
}
```
**Appel :** `compare_to_normal({"incident_id": "incident_11"})`
```json
{
 "incident": "incident_11",
 "flux_compares_aux_flux_normaux": [
  {
   "mesure": "duree_flux_s",
   "mediane_incident": 3.625,
   "mediane_normale": 0.066,
   "normaux_plus_petits_pct": 72.3,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 27.7
  },
  {
   "mesure": "paquets_envoyes",
   "mediane_incident": 18.0,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 90.5,
   "normaux_egaux_pct": 0.8,
   "normaux_plus_grands_pct": 8.7
  },
  {
   "mesure": "paquets_recus",
   "mediane_incident": 19.0,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 92.3,
   "normaux_egaux_pct": 0.7,
   "normaux_plus_grands_pct": 7.1
  },
  {
   "mesure": "octets_envoyes",
   "mediane_incident": 1630.0,
   "mediane_normale": 88.0,
   "normaux_plus_petits_pct": 91.9,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 8.1
  },
  {
   "mesure": "octets_recus",
   "mediane_incident": 3363.0,
   "mediane_normale": 220.0,
   "normaux_plus_petits_pct": 80.8,
   "normaux_egaux_pct": 0.1,
   "normaux_plus_grands_pct": 19.2
  },
  {
   "mesure": "plus_longue_pause_s",
   "mediane_incident": 3.539,
   "mediane_normale": 0.055,
   "normaux_plus_petits_pct": 72.6,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 27.4
  },
  {
   "mesure": "paquets_RST",
   "mediane_incident": 0.0,
   "mediane_normale": 0.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 98.5,
   "normaux_plus_grands_pct": 1.5
  },
  {
   "mesure": "connexions_par_minute",
   "mediane_incident": 23.0,
   "mediane_normale": 249.0,
   "normaux_plus_petits_pct": 8.0,
   "normaux_egaux_pct": 0.4,
   "normaux_plus_grands_pct": 91.6
  },
  {
   "mesure": "ports_differents_par_minute",
   "mediane_incident": 5.0,
   "mediane_normale": 4.0,
   "normaux_plus_petits_pct": 69.2,
   "normaux_egaux_pct": 15.2,
   "normaux_plus_grands_pct": 15.6
  },
  {
   "mesure": "machines_differentes_par_minute",
   "mediane_incident": 4.0,
   "mediane_normale": 35.0,
   "normaux_plus_petits_pct": 21.3,
   "normaux_egaux_pct": 2.5,
   "normaux_plus_grands_pct": 76.2
  },
  {
   "mesure": "part_RST_par_minute",
   "mediane_incident": 0.25,
   "mediane_normale": 0.001,
   "normaux_plus_petits_pct": 99.0,
   "normaux_egaux_pct": 0.1,
   "normaux_plus_grands_pct": 1.0
  },
  {
   "mesure": "score_anomalie",
   "mediane_incident": 0.361,
   "mediane_normale": 0.004,
   "normaux_plus_petits_pct": 99.6,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 0.4
  }
 ],
 "incident_compare_aux_fausses_alertes_passees": [
  {
   "mesure": "nb_flux",
   "valeur_incident": 14.0,
   "mediane_fausses_alertes": 2.0,
   "fausses_alertes_plus_petites_pct": 87.9,
   "fausses_alertes_egales_pct": 0.6,
   "fausses_alertes_plus_grandes_pct": 11.5
  },
  {
   "mesure": "duree_s",
   "valeur_incident": 562.732,
   "mediane_fausses_alertes": 2.014,
   "fausses_alertes_plus_petites_pct": 85.9,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 14.1
  },
  {
   "mesure": "nb_ports",
   "valeur_incident": 8.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 94.2,
   "fausses_alertes_egales_pct": 1.1,
   "fausses_alertes_plus_grandes_pct": 4.7
  },
  {
   "mesure": "nb_machines",
   "valeur_incident": 7.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 88.0,
   "fausses_alertes_egales_pct": 2.4,
   "fausses_alertes_plus_grandes_pct": 9.6
  },
  {
   "mesure": "score_max",
   "valeur_incident": 0.929,
   "mediane_fausses_alertes": 0.435,
   "fausses_alertes_plus_petites_pct": 88.6,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 11.4
  }
 ],
 "nb_fausses_alertes_de_reference": 1091,
 "attention": "Les flux d'un incident ont été choisis parce qu'ils semblaient anormaux. Des valeurs rares y sont donc attendues, même pour une fausse alerte. La comparaison aux fausses alertes passées est plus parlante."
}
```
**Appel :** `get_flows({"incident_id": "incident_11", "n": 10})`
```json
{
 "incident": "incident_11",
 "nb_flux_total": 14,
 "flux": [
  {
   "temps_s": 0.0,
   "destination": "machine_D",
   "zone": "externe",
   "port": 80,
   "protocole": "TCP",
   "duree_flux_s": 8.076,
   "paquets_envoyes": 163.0,
   "paquets_recus": 285.0,
   "octets_envoyes": 1290.0,
   "octets_recus": 463140.0,
   "plus_longue_pause_s": 5.005,
   "paquets_RST": 0.0,
   "connexions_par_minute": 111.0,
   "ports_differents_par_minute": 3.0,
   "machines_differentes_par_minute": 10.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.207
  },
  {
   "temps_s": 177.554,
   "destination": "machine_E",
   "zone": "externe",
   "port": 443,
   "protocole": "TCP",
   "duree_flux_s": 4.125,
   "paquets_envoyes": 5.0,
   "paquets_recus": 1.0,
   "octets_envoyes": 123.0,
   "octets_recus": 46.0,
   "plus_longue_pause_s": 4.031,
   "paquets_RST": 0.0,
   "connexions_par_minute": 8.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 3.0,
   "part_RST_par_minute": 0.25,
   "score_anomalie": 0.218
  },
  {
   "temps_s": 191.393,
   "destination": "machine_C",
   "zone": "interne",
   "port": 135,
   "protocole": "TCP",
   "duree_flux_s": 14.926,
   "paquets_envoyes": 15.0,
   "paquets_recus": 8.0,
   "octets_envoyes": 856.0,
   "octets_recus": 952.0,
   "plus_longue_pause_s": 14.75,
   "paquets_RST": 0.0,
   "connexions_par_minute": 8.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 3.0,
   "part_RST_par_minute": 0.25,
   "score_anomalie": 0.251
  },
  {
   "temps_s": 191.394,
   "destination": "machine_C",
   "zone": "interne",
   "port": 49666,
   "protocole": "TCP",
   "duree_flux_s": 34.925,
   "paquets_envoyes": 17.0,
   "paquets_recus": 14.0,
   "octets_envoyes": 5086.0,
   "octets_recus": 1986.0,
   "plus_longue_pause_s": 34.859,
   "paquets_RST": 0.0,
   "connexions_par_minute": 8.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 3.0,
   "part_RST_par_minute": 0.25,
   "score_anomalie": 0.472
  },
  {
   "temps_s": 234.478,
   "destination": "machine_B",
   "zone": "interne",
   "port": 22,
   "protocole": "TCP",
   "duree_flux_s": 1.404,
   "paquets_envoyes": 37.0,
   "paquets_recus": 44.0,
   "octets_envoyes": 2568.0,
   "octets_recus": 6954.0,
   "plus_longue_pause_s": 0.952,
   "paquets_RST": 0.0,
   "connexions_par_minute": 23.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 4.0,
   "part_RST_par_minute": 0.522,
   "score_anomalie": 0.865
  },
  {
   "temps_s": 235.883,
   "destination": "machine_B",
   "zone": "interne",
   "port": 22,
   "protocole": "TCP",
   "duree_flux_s": 1.425,
   "paquets_envoyes": 39.0,
   "paquets_recus": 44.0,
   "octets_envoyes": 2632.0,
   "octets_recus": 6634.0,
   "plus_longue_pause_s": 0.958,
   "paquets_RST": 0.0,
   "connexions_par_minute": 23.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 4.0,
   "part_RST_par_minute": 0.522,
   "score_anomalie": 0.868
  },
  {
   "temps_s": 250.596,
   "destination": "machine_B",
   "zone": "interne",
   "port": 43669,
   "protocole": "TCP",
   "duree_flux_s": 0.028,
   "paquets_envoyes": 15.0,
   "paquets_recus": 6.0,
   "octets_envoyes": 18449.0,
   "octets_recus": 0.0,
   "plus_longue_pause_s": 0.022,
   "paquets_RST": 0.0,
   "connexions_par_minute": 23.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 4.0,
   "part_RST_par_minute": 0.522,
   "score_anomalie": 0.723
  },
  {
   "temps_s": 273.365,
   "destination": "machine_G",
   "zone": "externe",
   "port": 443,
   "protocole": "TCP",
   "duree_flux_s": 118.364,
   "paquets_envoyes": 14.0,
   "paquets_recus": 12.0,
   "octets_envoyes": 1157.0,
   "octets_recus": 4740.0,
   "plus_longue_pause_s": 58.845,
   "paquets_RST": 0.0,
   "connexions_par_minute": 23.0,
   "ports_differents_par_minute": 5.0,
   "machines_differentes_par_minute": 4.0,
   "part_RST_par_minute": 0.522,
   "score_anomalie": 0.929
  },
  {
   "temps_s": 561.305,
   "destination": "machine_B",
   "zone": "interne",
   "port": 22,
   "protocole": "TCP",
   "duree_flux_s": 1.427,
   "paquets_envoyes": 39.0,
   "paquets_recus": 46.0,
   "octets_envoyes": 2568.0,
   "octets_recus": 6954.0,
   "plus_longue_pause_s": 0.954,
   "paquets_RST": 0.0,
   "connexions_par_minute": 139.0,
   "ports_differents_par_minute": 4.0,
   "machines_differentes_par_minute": 22.0,
   "part_RST_par_minute": 0.173,
   "score_anomalie": 0.183
  },
  {
   "temps_s": 562.732,
   "destination": "machine_B",
   "zone": "interne",
   "port": 22,
   "protocole": "TCP",
   "duree_flux_s": 1.408,
   "paquets_envoyes": 39.0,
   "paquets_recus": 44.0,
   "octets_envoyes": 2632.0,
   "octets_recus": 6634.0,
   "plus_longue_pause_s": 0.955,
   "paquets_RST": 0.0,
   "connexions_par_minute": 139.0,
   "ports_differents_par_minute": 4.0,
   "machines_differentes_par_minute": 22.0,
   "part_RST_par_minute": 0.173,
   "score_anomalie": 0.187
  }
 ]
}
```
**Décision :**
```json
{
 "decision": "attaque",
 "confiance": "moyenne",
 "preuves": [
  "Flux vers machine_D (externe) port 80 : octets_envoyes 1290.0 et octets_recus 463140.0 en 8.076 s, soit une réponse très grosse à une petite demande",
  "Flux vers machine_B (interne) port 43669 : octets_envoyes 18449.0 et octets_recus 0.0, envoi de données sans réponse",
  "Flux vers machine_C (interne) sur les ports 135 puis 49666, avec une pause de 34.859 s sur le second, comme un accès RPC",
  "Port 22 contacté 4 fois vers machine_B (flux à 234.478, 235.883, 561.305 et 562.732 s), avec part_RST 0.522 sur la minute la plus chargée"
 ],
 "manque": "Je voudrais savoir ce qui est transféré dans les 463140.0 octets reçus de machine_D et les 18449.0 octets envoyés à machine_B, ainsi que si les connexions SSH et RPC vers machine_B et machine_C sont attendues pour machine_A (inventaire, comptes, historique). Des journaux d'authentification ou de processus sur machine_A et machine_C confirmeraient l'attaque.",
 "chiffres_non_verifies": [],
 "tours": 2
}
```

## incident_17 · vérité (jamais montrée au LLM) : {'ftp_patator': 600}

**Appel :** `get_incident({"incident_id": "incident_17"})`
```json
{
 "incident": "incident_17",
 "machine_source": "machine_A",
 "zone_source": "interne",
 "duree_s": 550.222,
 "nb_flux_en_alerte": 600,
 "nb_machines_contactees": 1,
 "machines_les_plus_contactees": [
  {
   "machine": "machine_B",
   "zone": "interne",
   "nb_flux": 600
  }
 ],
 "nb_ports_contactes": 1,
 "ports_les_plus_contactes": [
  {
   "port": 21,
   "nb_flux": 600
  }
 ],
 "protocoles": {
  "TCP": 600
 },
 "score_anomalie": {
  "max": 0.388,
  "moyen": 0.36,
  "seuil_alerte": 0.182
 },
 "maximum_par_minute_de_la_source": {
  "sens": "Toute l'activité de la machine source pendant la minute la plus chargée, trafic normal compris. Un poste ordinaire contacte souvent des dizaines de machines par minute.",
  "connexions": 70.0,
  "ports_differents": 1.0,
  "machines_differentes": 1.0,
  "part_RST": 0.0
 },
 "indice_random_forest": {
  "etiquette_majoritaire": "ftp_patator",
  "part_pct": 100.0,
  "sens": "Le Random Forest trouve que ces flux ressemblent à cette attaque. Il se trompe souvent de nom.",
  "avertissement": "Indice non vérifié, à confronter aux autres faits."
 }
}
```
**Appel :** `compare_to_normal({"incident_id": "incident_17"})`
```json
{
 "incident": "incident_17",
 "flux_compares_aux_flux_normaux": [
  {
   "mesure": "duree_flux_s",
   "mediane_incident": 9.0,
   "mediane_normale": 0.066,
   "normaux_plus_petits_pct": 81.1,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 18.9
  },
  {
   "mesure": "paquets_envoyes",
   "mediane_incident": 9.0,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 76.4,
   "normaux_egaux_pct": 2.3,
   "normaux_plus_grands_pct": 21.3
  },
  {
   "mesure": "paquets_recus",
   "mediane_incident": 15.0,
   "mediane_normale": 2.0,
   "normaux_plus_petits_pct": 89.0,
   "normaux_egaux_pct": 1.0,
   "normaux_plus_grands_pct": 10.0
  },
  {
   "mesure": "octets_envoyes",
   "mediane_incident": 106.0,
   "mediane_normale": 88.0,
   "normaux_plus_petits_pct": 58.9,
   "normaux_egaux_pct": 0.2,
   "normaux_plus_grands_pct": 40.9
  },
  {
   "mesure": "octets_recus",
   "mediane_incident": 188.0,
   "mediane_normale": 220.0,
   "normaux_plus_petits_pct": 41.8,
   "normaux_egaux_pct": 0.8,
   "normaux_plus_grands_pct": 57.5
  },
  {
   "mesure": "plus_longue_pause_s",
   "mediane_incident": 3.278,
   "mediane_normale": 0.055,
   "normaux_plus_petits_pct": 72.5,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 27.5
  },
  {
   "mesure": "paquets_RST",
   "mediane_incident": 0.0,
   "mediane_normale": 0.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 98.5,
   "normaux_plus_grands_pct": 1.5
  },
  {
   "mesure": "connexions_par_minute",
   "mediane_incident": 67.0,
   "mediane_normale": 249.0,
   "normaux_plus_petits_pct": 17.1,
   "normaux_egaux_pct": 0.1,
   "normaux_plus_grands_pct": 82.7
  },
  {
   "mesure": "ports_differents_par_minute",
   "mediane_incident": 1.0,
   "mediane_normale": 4.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 9.5,
   "normaux_plus_grands_pct": 90.5
  },
  {
   "mesure": "machines_differentes_par_minute",
   "mediane_incident": 1.0,
   "mediane_normale": 35.0,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 9.1,
   "normaux_plus_grands_pct": 90.9
  },
  {
   "mesure": "part_RST_par_minute",
   "mediane_incident": 0.0,
   "mediane_normale": 0.001,
   "normaux_plus_petits_pct": 0.0,
   "normaux_egaux_pct": 49.4,
   "normaux_plus_grands_pct": 50.6
  },
  {
   "mesure": "score_anomalie",
   "mediane_incident": 0.36,
   "mediane_normale": 0.004,
   "normaux_plus_petits_pct": 99.5,
   "normaux_egaux_pct": 0.0,
   "normaux_plus_grands_pct": 0.5
  }
 ],
 "incident_compare_aux_fausses_alertes_passees": [
  {
   "mesure": "nb_flux",
   "valeur_incident": 600.0,
   "mediane_fausses_alertes": 2.0,
   "fausses_alertes_plus_petites_pct": 99.9,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 0.1
  },
  {
   "mesure": "duree_s",
   "valeur_incident": 550.222,
   "mediane_fausses_alertes": 2.014,
   "fausses_alertes_plus_petites_pct": 85.8,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 14.2
  },
  {
   "mesure": "nb_ports",
   "valeur_incident": 1.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 0.0,
   "fausses_alertes_egales_pct": 53.7,
   "fausses_alertes_plus_grandes_pct": 46.3
  },
  {
   "mesure": "nb_machines",
   "valeur_incident": 1.0,
   "mediane_fausses_alertes": 1.0,
   "fausses_alertes_plus_petites_pct": 0.0,
   "fausses_alertes_egales_pct": 54.8,
   "fausses_alertes_plus_grandes_pct": 45.2
  },
  {
   "mesure": "score_max",
   "valeur_incident": 0.388,
   "mediane_fausses_alertes": 0.435,
   "fausses_alertes_plus_petites_pct": 36.9,
   "fausses_alertes_egales_pct": 0.0,
   "fausses_alertes_plus_grandes_pct": 63.1
  }
 ],
 "nb_fausses_alertes_de_reference": 1091,
 "attention": "Les flux d'un incident ont été choisis parce qu'ils semblaient anormaux. Des valeurs rares y sont donc attendues, même pour une fausse alerte. La comparaison aux fausses alertes passées est plus parlante."
}
```
**Appel :** `get_flows({"incident_id": "incident_17", "n": 5})`
```json
{
 "incident": "incident_17",
 "nb_flux_total": 600,
 "flux": [
  {
   "temps_s": 0.0,
   "destination": "machine_B",
   "zone": "interne",
   "port": 21,
   "protocole": "TCP",
   "duree_flux_s": 9.4,
   "paquets_envoyes": 9.0,
   "paquets_recus": 15.0,
   "octets_envoyes": 94.0,
   "octets_recus": 188.0,
   "plus_longue_pause_s": 3.477,
   "paquets_RST": 0.0,
   "connexions_par_minute": 67.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.363
  },
  {
   "temps_s": 138.09,
   "destination": "machine_B",
   "zone": "interne",
   "port": 21,
   "protocole": "TCP",
   "duree_flux_s": 9.566,
   "paquets_envoyes": 9.0,
   "paquets_recus": 15.0,
   "octets_envoyes": 103.0,
   "octets_recus": 188.0,
   "plus_longue_pause_s": 3.753,
   "paquets_RST": 0.0,
   "connexions_par_minute": 68.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.375
  },
  {
   "temps_s": 270.217,
   "destination": "machine_B",
   "zone": "interne",
   "port": 21,
   "protocole": "TCP",
   "duree_flux_s": 8.967,
   "paquets_envoyes": 9.0,
   "paquets_recus": 15.0,
   "octets_envoyes": 106.0,
   "octets_recus": 188.0,
   "plus_longue_pause_s": 3.369,
   "paquets_RST": 0.0,
   "connexions_par_minute": 69.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.37
  },
  {
   "temps_s": 411.364,
   "destination": "machine_B",
   "zone": "interne",
   "port": 21,
   "protocole": "TCP",
   "duree_flux_s": 10.161,
   "paquets_envoyes": 9.0,
   "paquets_recus": 15.0,
   "octets_envoyes": 115.0,
   "octets_recus": 188.0,
   "plus_longue_pause_s": 3.521,
   "paquets_RST": 0.0,
   "connexions_par_minute": 62.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.34
  },
  {
   "temps_s": 550.222,
   "destination": "machine_B",
   "zone": "interne",
   "port": 21,
   "protocole": "TCP",
   "duree_flux_s": 9.47,
   "paquets_envoyes": 9.0,
   "paquets_recus": 15.0,
   "octets_envoyes": 99.0,
   "octets_recus": 188.0,
   "plus_longue_pause_s": 3.391,
   "paquets_RST": 0.0,
   "connexions_par_minute": 67.0,
   "ports_differents_par_minute": 1.0,
   "machines_differentes_par_minute": 1.0,
   "part_RST_par_minute": 0.0,
   "score_anomalie": 0.354
  }
 ]
}
```
**Décision :**
```json
{
 "decision": "attaque",
 "confiance": "moyenne",
 "preuves": [
  "600 flux TCP en 550.222 s, tous vers machine_B sur le port 21 (FTP), soit une série répétée vers un seul service",
  "Médiane de flux par fausse alerte passée : 2.0 ; l'incident en compte 600, plus que 99.9% des fausses alertes passées",
  "Chaque session dure environ 9 s (duree_flux_s 8.967 à 10.161) avec une pause d'environ 3.4 s (plus_longue_pause_s 3.369 à 3.753), soit un rythme régulier et répétitif, cohérent avec des essais de connexion automatisés",
  "Le Random Forest nomme ftp_patator avec 100.0 % des flux, indice cohérent avec les faits, non vérifié"
 ],
 "manque": "Le contenu des sessions FTP : codes de réponse (530 ou échecs d'authentification), noms d'utilisateur tentés et issue des connexions. Ces informations confirmeraient une attaque par force brute ; sans elles, le motif reste une présomption forte.",
 "chiffres_non_verifies": [],
 "tours": 2
}
```
