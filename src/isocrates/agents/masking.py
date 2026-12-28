"""Masquage d'un incident avant de l'envoyer au LLM, et contrôle automatique du masquage.

- Une IP devient machine_A, machine_B... On garde seulement « interne » ou « externe ».
- Une date devient un temps en secondes depuis le début de l'incident.
- flow_id, IP, dates et vraie étiquette ne doivent jamais apparaître dans un texte envoyé.
"""
import ipaddress
import re
import string

FORBIDDEN_WORDS = ["lycos", "cicids", "cic-ids"]


def machine_name(position):
    """0 -> machine_A, 25 -> machine_Z, 26 -> machine_AA, 27 -> machine_AB..."""
    letters = string.ascii_uppercase
    if position < 26:
        return "machine_" + letters[position]
    return "machine_" + letters[position // 26 - 1] + letters[position % 26]


def machine_zone(ip):
    """« interne » pour une adresse privée (192.168.x.x, 172.16.x.x, 10.x.x.x), sinon « externe ».
    C'est la règle standard des adresses privées : elle n'utilise aucune connaissance du banc d'essai."""
    if ipaddress.ip_address(ip).is_private:
        return "interne"
    return "externe"


def build_machine_names(flows):
    """Donne un nom à chaque IP d'un incident : la source est machine_A, puis les plus contactées."""
    names = {}
    names[flows["src_addr"].iloc[0]] = machine_name(0)
    for ip in flows["dst_addr"].value_counts().index:
        if ip not in names:
            names[ip] = machine_name(len(names))
    return names


def find_leaks(text, flows=None):
    """Liste les fuites trouvées dans un texte. Une liste vide veut dire que le masquage est bon."""
    leaks = []
    if re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text):
        leaks.append("adresse IP")
    if re.search(r"\b20\d\d-\d\d-\d\d", text) or re.search(r"\b\d\d:\d\d:\d\d\b", text):
        leaks.append("date ou heure")
    if re.search(r"\b\d{13,}\b", text):
        leaks.append("timestamp")
    for word in FORBIDDEN_WORDS:
        if word in text.lower():
            leaks.append("nom du jeu de données : " + word)
    for word in ["flow_id", "src_addr", "dst_addr", "verite", "vraie_etiquette"]:
        if word in text:
            leaks.append("champ interdit : " + word)
    if flows is not None:
        for column in ["src_addr", "dst_addr"]:
            for ip in flows[column].unique():
                if str(ip) in text:
                    leaks.append("IP réelle de " + column)
    return leaks


def check_masking(text, flows=None):
    """Arrête le programme si une information interdite est présente."""
    leaks = find_leaks(text, flows)
    if len(leaks) > 0:
        raise ValueError("Masquage incomplet : " + ", ".join(leaks))
