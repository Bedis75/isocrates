"""Petites fonctions du notebook 08 : intervalles, comparaison de deux versions, relecture des anciens résultats."""
import json
import math
import re

from isocrates.ml.data import ROOT

Z_95 = 1.96                    # valeur de la loi normale pour un intervalle à 95 %
THIS_STEP = "## Étape 23"      # le journal est comparé seulement avant cette étape


def wilson(k, n):
    """Intervalle de confiance à 95 % de la proportion k / n (méthode de Wilson).

    Il donne les valeurs de la vraie proportion qui restent compatibles avec ce qu'on a observé.
    Il reste correct quand n est petit, et quand k vaut 0 ou n.
    Exemple : 0 sur 13 donne environ 0 % à 23 %, donc « aucune erreur vue » ne veut pas dire « jamais d'erreur »."""
    share = k / n
    denominator = 1 + Z_95 ** 2 / n
    center = (share + Z_95 ** 2 / (2 * n)) / denominator
    half_width = Z_95 * math.sqrt(share * (1 - share) / n + Z_95 ** 2 / (4 * n ** 2)) / denominator
    return max(0.0, center - half_width), min(1.0, center + half_width)


def mcnemar_exact(only_first, only_second):
    """Test de McNemar exact. Renvoie p, entre 0 et 1.

    On compare deux versions sur les MÊMES incidents. Seuls comptent les incidents où une seule des deux réussit :
    only_first et only_second. Si les deux se valent, chacun de ces incidents est un tirage à pile ou face.
    p = la chance d'obtenir un partage au moins aussi déséquilibré avec une pièce équilibrée."""
    n = only_first + only_second
    if n == 0:
        return 1.0   # les deux versions réussissent sur les mêmes incidents : aucune différence
    smallest = min(only_first, only_second)
    probability = 0.0
    for k in range(smallest + 1):
        probability += math.comb(n, k) / 2 ** n
    return min(1.0, 2 * probability)   # x 2 : le déséquilibre peut aller dans les deux sens


def compare_pairs(first, second):
    """first et second : {incident: réussi ou non}, avec les mêmes incidents. Renvoie le détail de la comparaison."""
    assert set(first) == set(second), "les deux versions n'ont pas les mêmes incidents"
    only_first = 0
    only_second = 0
    for incident_id in first:
        if first[incident_id] and not second[incident_id]:
            only_first += 1
        if second[incident_id] and not first[incident_id]:
            only_second += 1
    return {"n": len(first), "réussites 1": sum(first.values()), "réussites 2": sum(second.values()),
            "seulement 1": only_first, "seulement 2": only_second, "p": mcnemar_exact(only_first, only_second)}


def french(value, decimals=0):
    """Nombre écrit à la française, comme dans le journal : 1 234,5."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", " ").replace(".", ",")


def percent(share, decimals=0):
    """0.123 -> « 12 % »."""
    return french(100 * share, decimals) + " %"


def share_text(k, n):
    """« 8 sur 13 (36 à 82 %) » : le nombre observé et son intervalle à 95 %."""
    low, high = wilson(k, n)
    return str(k) + " sur " + str(n) + " (" + french(100 * low) + " à " + percent(high) + ")"


def output_list(name):
    """Liste des textes affichés par un notebook déjà exécuté, un par sortie."""
    with open(ROOT / "notebooks" / name, encoding="utf-8") as f:
        notebook = json.load(f)
    texts = []
    for cell in notebook["cells"]:
        for output in cell.get("outputs", []):
            texts.append("".join(output.get("text", [])))
            texts.append("".join(output.get("data", {}).get("text/plain", [])))
    return texts


def notebook_outputs(name):
    """Tout le texte affiché par un notebook déjà exécuté."""
    return "\n".join(output_list(name))


def output_with(name, words):
    """La seule sortie du notebook qui contient ces mots (par exemple le titre d'une colonne)."""
    found = [text for text in output_list(name) if words in text]
    if len(found) != 1:
        raise ValueError(str(len(found)) + " sorties au lieu de 1 avec : " + words)
    return found[0]


def table_line(table_text, name):
    """Tous les nombres de la ligne `name` d'un tableau affiché. Un tableau large est affiché en plusieurs morceaux :
    on les met bout à bout, dans l'ordre des colonnes."""
    numbers = []
    for line in table_text.split("\n"):
        words = line.split()
        if len(words) > 1 and words[0] == name:
            for word in words[1:]:
                numbers.append(float(word))
    return numbers


def read_numbers(text, pattern):
    """Nombres trouvés par une expression régulière dans une sortie de notebook. S'arrête s'il y a zéro ou plusieurs résultats."""
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError(str(len(matches)) + " résultats au lieu de 1 pour : " + pattern)
    groups = matches[0]
    if isinstance(groups, str):
        groups = (groups,)
    numbers = []
    for group in groups:
        numbers.append(float(group))
    return numbers


def old_journal():
    """Le journal avant l'étape 23, sans le gras ni les espaces en double."""
    text = (ROOT / "JOURNAL.md").read_text(encoding="utf-8")
    text = text.split(THIS_STEP)[0].replace("**", "")
    return re.sub(r"[ \u00a0\u202f]+", " ", text)
