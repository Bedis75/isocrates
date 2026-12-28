"""Lecture des fiches ATT&CK (techniques, mitigations) et D3FEND.

Une fiche est un dictionnaire : doc_id, type, name, tactic, text.
Une technique a en plus « mitigations » : ses mitigations officielles, avec la façon de les appliquer.

Sources : MITRE ATT&CK Enterprise (JSON STIX, dépôt mitre-attack/attack-stix-data) et MITRE D3FEND (CSV).
"""
import csv
import json
import re

from isocrates.rag.config import D3FEND, MITIGATION, TECHNIQUE


def clean_text(text):
    """Enlève ce qui n'aide pas la recherche : citations, balises HTML, adresses des liens, espaces en trop."""
    text = re.sub(r"\(Citation: [^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)   # [texte](lien) -> texte
    text = re.sub(r"</?code>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_active(stix_object):
    """Vrai si l'objet n'est ni révoqué (remplacé) ni obsolète."""
    revoked = stix_object.get("revoked", False)
    deprecated = stix_object.get("x_mitre_deprecated", False)
    return not revoked and not deprecated


def attack_id(stix_object):
    """Identifiant public (T1046, M1031...) d'un objet STIX."""
    for reference in stix_object["external_references"]:
        if reference["source_name"] == "mitre-attack":
            return reference["external_id"]
    return None


def tactic_names(stix_object):
    """Tactiques d'une technique, séparées par des virgules. ChromaDB préfère un texte à une liste."""
    names = []
    for phase in stix_object.get("kill_chain_phases", []):
        names.append(phase["phase_name"])
    return ", ".join(names)


def load_attack(path):
    """Lit le fichier STIX et renvoie la liste des fiches techniques et mitigations."""
    with open(path, encoding="utf-8") as f:
        objects = json.load(f)["objects"]

    fiches = []
    fiche_by_stix_id = {}   # identifiant interne STIX -> fiche, pour suivre les relations
    for stix_object in objects:
        if stix_object["type"] == "attack-pattern":
            fiche_type = TECHNIQUE
        elif stix_object["type"] == "course-of-action":
            fiche_type = MITIGATION
        else:
            continue
        if not is_active(stix_object):
            continue

        fiche = {
            "doc_id": attack_id(stix_object),
            "type": fiche_type,
            "name": stix_object["name"],
            "tactic": tactic_names(stix_object),   # vide pour une mitigation
            "text": clean_text(stix_object["description"]),
        }
        if fiche_type == TECHNIQUE:
            fiche["mitigations"] = []
        fiches.append(fiche)
        fiche_by_stix_id[stix_object["id"]] = fiche

    # Relations officielles « telle mitigation atténue telle technique »
    for stix_object in objects:
        if stix_object["type"] != "relationship" or stix_object["relationship_type"] != "mitigates":
            continue
        mitigation = fiche_by_stix_id.get(stix_object["source_ref"])
        technique = fiche_by_stix_id.get(stix_object["target_ref"])
        if mitigation is None or technique is None or not is_active(stix_object):
            continue
        technique["mitigations"].append({
            "doc_id": mitigation["doc_id"],
            "name": mitigation["name"],
            "how": clean_text(stix_object.get("description", "")),
        })
    return fiches


def load_d3fend(path):
    """Lit le CSV de D3FEND. Renvoie (fiches, identifiants exclus car sans définition)."""
    fiches = []
    excluded = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            # Le nom est dans une de ces 3 colonnes, selon le niveau de la technique
            name = row["D3FEND Technique"] or row["D3FEND Technique Level 0"] or row["D3FEND Technique Level 1"]
            text = clean_text(row["Definition"])
            if text == "":
                excluded.append(row["ID"])
                continue
            fiches.append({
                "doc_id": row["ID"],
                "type": D3FEND,
                "name": name,
                "tactic": row["D3FEND Tactic"],
                "text": text,
            })
    return fiches, excluded


def load_d3fend_links(links_path, names_path, technique_ids):
    """Liens officiels entre techniques ATT&CK et défenses D3FEND.

    Renvoie {technique: [{doc_id, name, tactic}, ...]}, avec une liste vide si aucun lien n'existe.
    D3FEND déduit ces liens d'objets communs (par exemple « mot de passe »).
    Le fichier donne surtout les sous-techniques : une technique parente reçoit donc aussi leurs défenses."""
    id_by_name = {}
    with open(names_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name = row["D3FEND Technique"] or row["D3FEND Technique Level 0"] or row["D3FEND Technique Level 1"]
            id_by_name[name] = row["ID"]

    links = {}
    for technique_id in technique_ids:
        links[technique_id] = {}   # dictionnaire, pour ne pas compter deux fois la même défense
    with open(links_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            technique_id = row["off_tech_id"]
            parent_id = technique_id.split(".")[0]
            name = row["def_tech_label"]
            if name not in id_by_name:
                continue
            defense = {"doc_id": id_by_name[name], "name": name, "tactic": row["def_tactic_label"]}
            for linked_id in [technique_id, parent_id]:
                if linked_id in links:
                    links[linked_id][defense["doc_id"]] = defense

    result = {}
    for technique_id, defenses in links.items():
        result[technique_id] = list(defenses.values())
    return result
