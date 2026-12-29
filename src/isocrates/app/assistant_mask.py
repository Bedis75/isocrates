"""Masquage de l'assistant : aucune vraie adresse ne part vers le LLM, et elles reviennent à l'affichage.

Différence avec les rapports : dans un rapport, « machine_B » change de sens d'un cas à l'autre.
Ici, une adresse a UN seul nom (machine_07) pour tous les cas, sinon on ne pourrait pas les comparer.
"""
import ipaddress
import re

from isocrates.agents.masking import FORBIDDEN_WORDS, check_masking

IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"
REPORT_NAME = r"(?i:machine)_([A-Z]+)(?: \(" + IPV4 + r"\))?"   # « machine_B » ou « machine_B (adresse) »
PRIVATE_FIELDS = ["flow_id", "src_addr", "dst_addr", "verite", "vraie_etiquette"]


def name_machines(incidents, facts):
    """{adresse: machine_01...}, dans l'ordre où les machines apparaissent.

    Seuls les cas déjà arrivés sont donnés ici. Un cas de plus ajoute des noms, mais ne change pas les anciens."""
    names = {}
    for incident in incidents:
        for ip in facts[incident["numero"]]["adresses"].values():
            if ip not in names:
                names[ip] = "machine_" + str(len(names) + 1).zfill(2)
    return names


def is_ipv6(text):
    """Vrai pour une adresse IPv6. Une heure comme 12:30:45 n'en est pas une."""
    try:
        return ipaddress.ip_address(text).version == 6
    except ValueError:
        return False


def mask_text(text, names, unknown, addresses=None):
    """Remplace adresses, dates et noms interdits.

    names : {adresse: machine_01} pour les machines déjà vues.
    unknown : adresses tapées par l'analyste et absentes des cas, complété ici ({adresse: adresse_inconnue_1}).
    addresses : {machine_A: adresse} du cas dont vient le texte, pour comprendre « machine_A »."""
    def hide_ip(match):
        ip = match.group(0)
        if ip in names:
            return names[ip]
        if ip not in unknown:
            unknown[ip] = "adresse_inconnue_" + str(len(unknown) + 1)
        return unknown[ip]

    def rename(match):
        name = "machine_" + match.group(1)
        if addresses is None or name not in addresses:
            return "machine inconnue"
        return names[addresses[name]]

    def hide_ipv6(match):
        if is_ipv6(match.group(0)):
            return hide_ip(match)
        return match.group(0)

    text = re.sub(REPORT_NAME + r"(?![A-Za-z0-9])", rename, text)
    text = re.sub(IPV4, hide_ip, text)
    text = re.sub(r"[0-9a-fA-F:]*:[0-9a-fA-F:]*:[0-9a-fA-F:]*", hide_ipv6, text)
    # Les vraies dates diraient de quel jeu de données il s'agit
    text = re.sub(r"\b20\d\d-\d\d-\d\d", "[date]", text)
    text = re.sub(r"\b\d\d:\d\d:\d\d\b", "[heure]", text)
    text = re.sub(r"\d{13,}", "[nombre long]", text)
    for word in FORBIDDEN_WORDS + PRIVATE_FIELDS:
        text = re.sub(re.escape(word), "[mot masqué]", text, flags=re.IGNORECASE)
    return text


def mask_all(value, names, unknown, addresses=None):
    """La même chose dans un dictionnaire ou une liste, quel que soit le niveau."""
    if isinstance(value, dict):
        masked = {}
        for key, item in value.items():
            masked[key] = mask_all(item, names, unknown, addresses)
        return masked
    if isinstance(value, list):
        return [mask_all(item, names, unknown, addresses) for item in value]
    if isinstance(value, str):
        return mask_text(value, names, unknown, addresses)
    return value


def restore_text(text, names, unknown):
    """Remet les vraies adresses. À appeler seulement pour l'affichage, sur cet ordinateur."""
    by_name = {}
    for ip, name in list(names.items()) + list(unknown.items()):
        by_name[name] = ip

    def put_back(match):
        return by_name.get(match.group(0), match.group(0))
    return re.sub(r"machine_\d+|adresse_inconnue_\d+", put_back, text)
