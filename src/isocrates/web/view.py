"""Prépare ce que l'écran web affiche : des textes et des nombres simples, sans HTML.

Aucune écriture ici. Les règles de décision viennent de isocrates.app.logic : la page reçoit le résultat
(état, verrou, raison) et n'a rien à calculer.
"""
import re

from isocrates.app import assistant_tools, logic
from isocrates.app.assistant_mask import IPV4, REPORT_NAME, restore_text

MAX_DRAWN = 7   # machines contactées dessinées au plus
DECISIONS = {"attaque": "Attaque", "incertain": "Incertain", "fausse_alerte": "Fausse alerte"}
MONTHS = {"07": "juillet"}   # tous les cas du rejeu sont en juillet
# Période du rejeu, connue d'avance : l'axe de la frise ne change pas quand un cas arrive
TIMELINE = {"jours": [{"date": "2017-07-03", "nom": "3 juillet"}, {"date": "2017-07-04", "nom": "4 juillet"},
                      {"date": "2017-07-05", "nom": "5 juillet"}], "heure_min": 13, "heure_max": 19}
# Texte des boutons. Les valeurs sont celles de logic.CHOICES
BUTTONS = {logic.APPROVED: "Approuver", logic.REJECTED: "Rejeter", logic.CONFIRMS: "Confirme l'attaque",
           logic.DENIES: "Ne confirme pas", logic.NOT_DONE: "Pas encore faite", "attaque": "Attaque",
           "à surveiller": "À surveiller", logic.FALSE_ALERT: "Fausse alerte"}


# ---------- Textes ----------
def french_numbers(text):
    """« 7458.0 » -> « 7458 » et « 0.182 » -> « 0,182 ». Une adresse IP ou « T1499.002 » ne change pas."""
    def write(match):
        whole, decimals = match.group(1), match.group(2)
        if decimals.strip("0") == "":
            return whole
        return whole + "," + decimals
    return re.sub(r"(?<![\w.,-])(\d+)\.(\d+)(?!\d)(?!\.\d)", write, text)


def screen_text(text, context, number, show_addresses):
    """Un texte d'un rapport ou d'un commentaire, avec un seul nom par machine dans tout l'écran.

    Dans un rapport, « machine_B » change de sens d'un cas à l'autre. L'assistant, lui, dit « machine_02 » partout.
    L'écran utilise donc les noms de l'assistant. show_addresses : la vraie adresse à la place du nom."""
    names = context["noms"]
    addresses = context["faits"][number]["adresses"]

    def name_or_address(ip):
        return ip if show_addresses else names[ip]

    def from_report(match):
        name = "machine_" + match.group(1)
        if name in addresses:
            return name_or_address(addresses[name])
        return match.group(0)

    def from_ip(match):
        ip = match.group(0)
        if ip in names:
            return name_or_address(ip)
        return ip if show_addresses else "adresse masquée"

    text = logic.hide_ids(text, context["numeros"])
    text = re.sub(REPORT_NAME + r"(?![A-Za-z0-9])", from_report, text)
    text = re.sub(IPV4, from_ip, text)
    if show_addresses:
        text = restore_text(text, names, {})   # « machine_07 » écrit par l'analyste dans un commentaire
    return french_numbers(text)


def capital(text):
    return text[:1].upper() + text[1:]


def day_and_time(debut_utc):
    """« 2017-07-05 13:03:13 » -> ("5 juillet", "13:03:13")."""
    date, time = debut_utc.split(" ")
    _, month, day = date.split("-")
    return str(int(day)) + " " + MONTHS[month], time


# ---------- La liste ----------
def filters_of(incident, state):
    """Filtres où ce cas apparaît. Les 4 premiers sont ceux de l'écran Streamlit (logic.matches_filter)."""
    names = [name for name in logic.FILTERS if logic.matches_filter(incident, state, name)]
    if incident["rapport"]["decision"] != "fausse_alerte":   # les fausses alertes ont déjà leur filtre
        names.append(DECISIONS[incident["rapport"]["decision"]])
    return names


FILTER_LIST = [
    {"nom": logic.ALL, "texte": "Tous", "couleur": ""},
    {"nom": logic.TO_READ, "texte": "À lire", "couleur": ""},
    {"nom": logic.DONE, "texte": "Traités", "couleur": ""},
    {"nom": "Attaque", "texte": "Attaques", "couleur": "attaque"},
    {"nom": "Incertain", "texte": "Incertains", "couleur": "incertain"},
    {"nom": logic.DISCARDED, "texte": "Fausses alertes écartées", "couleur": "fausse_alerte"},
]


def case_line(incident, state):
    """Un cas dans la liste et dans la frise."""
    day, time = day_and_time(incident["debut_utc"])
    technique = incident["rapport"]["technique"]
    return {"numero": incident["numero"], "rang": incident["rang"], "date": incident["debut_utc"][:10], "jour": day,
            "heure": time, "decision": incident["rapport"]["decision"],
            "decision_texte": DECISIONS[incident["rapport"]["decision"]],
            "technique": technique["nom"] if technique is not None and technique["id"] is not None else "",
            "conclusion": state["conclusion"], "suspendue": logic.SUSPENDED in state["choix"].values(),
            "panne": len(incident["rapport"]["pannes"]) > 0, "filtres": filters_of(incident, state)}


def case_list(context):
    """Tous les cas arrivés, du plus prioritaire au moins prioritaire, et le nombre de cas par filtre."""
    lines = []
    for incident in logic.sort_by_priority(list(context["cas"].values())):
        lines.append(case_line(incident, context["etats"][incident["numero"]]))
    filters = []
    for item in FILTER_LIST:
        n = len([line for line in lines if item["nom"] in line["filtres"]])
        filters.append({**item, "nombre": n})
    return lines, filters


# ---------- Un cas ----------
def network_map(context, number, show_addresses):
    """La carte des machines. Tous les nombres viennent de faits_assistant.json, jamais du résumé du LLM."""
    facts = context["faits"][number]
    flows_by_name = {}   # connu seulement pour les 3 machines les plus contactées
    for target in facts["machines_les_plus_contactees"]:
        flows_by_name[target["machine"]] = target["nb_flux"]
    targets = []
    source = ""
    for name, ip in facts["adresses"].items():
        shown = ip if show_addresses else context["noms"][ip]
        if source == "":
            source = shown   # la première adresse est toujours la source (build_machine_names)
        elif len(targets) < MAX_DRAWN:
            targets.append({"nom": shown, "nb_flux": flows_by_name.get(name)})
    return {"source": source, "cibles": targets, "nb_flux": facts["nb_flux"], "nb_machines": facts["nb_machines_contactees"],
            "non_dessinees": facts["nb_machines_contactees"] - len(targets), "nb_ports": facts["nb_ports_contactes"],
            "port_principal": facts["ports_les_plus_contactes"][0]["port"], "duree_s": facts["duree_s"]}


def element_view(element, incident, state, clean):
    """Une vérification ou une action, avec son état, ses boutons, et la raison du verrou s'il y en a un."""
    default = logic.NOT_DONE if element["genre"] == logic.CHECK else "en attente"
    current = state["choix"].get(element["cle"], default)
    lock = ""
    if element["a_confirmer"]:
        lock = capital(logic.approval_problem(incident, state["choix"], state["conclusion"]))
    buttons = []
    for choice in logic.CHOICES[element["genre"]]:
        buttons.append({"valeur": choice, "texte": BUTTONS[choice], "choisi": choice == current,
                        "verrouille": choice == logic.APPROVED and lock != ""})
    effect = ""
    if element["freine"]:
        effect = "Peut couper du trafic normal"
    elif element["a_confirmer"]:
        effect = "Change le système"
    return {"cle": element["cle"], "genre": element["genre"], "id": element["id"] or "", "nom": element["nom"],
            "explication": clean(element["explication"]), "etat": current, "suspendue": current == logic.SUSPENDED,
            "effet": effect, "verrou": lock, "ajoutee_par_code": element["origine"] == logic.BY_CODE, "boutons": buttons}


def history(context, number, clean):
    """Les décisions du cas, de la plus récente à la plus ancienne."""
    lines = []
    for row in reversed(context["lignes_brutes"][number]):
        what = capital(row["genre"])
        if row["cle"] != "":
            what = what + " " + row["cle"]
        lines.append({"heure": row["heure"][:16].replace("T", " à "), "quoi": what, "choix": row["choix"],
                      "commentaire": clean(row["commentaire"])})
    return lines


def case_view(context, number, show_addresses):
    """Tout ce que la page montre d'un cas."""
    incident = context["cas"][number]
    state = context["etats"][number]
    report = incident["rapport"]

    def clean(text):
        return screen_text(text, context, number, show_addresses)

    conclusions = []
    for choice in ["attaque", "à surveiller", logic.FALSE_ALERT]:   # les mêmes que logic.CONCLUSIONS
        conclusions.append({"valeur": choice, "texte": BUTTONS[choice], "choisi": choice == state["conclusion"],
                            "verrouille": False})
    notes = [clean(note) for note in [incident["note_du_code"], report["note_d3fend"]] if note != ""]
    line = case_line(incident, state)
    technique = report["technique"] or {"id": None, "nom": ""}
    return {**line, "confiance": report["confiance"], "technique_id": technique["id"] or "",
            "technique_incertaine": report["technique"] is not None and technique["id"] is None,
            "rf": incident["rf"]["etiquette"], "rf_part": french_numbers(str(incident["rf"]["part_pct"])),
            "pannes": [clean(text) for text in report["pannes"]],
            "avertissements": [clean(text) for text in report["avertissements"]],
            "preuves": [clean(text) for text in report["preuves"]], "manque": clean(report["manque"]),
            "resume": clean(report["resume"]), "notes": notes, "carte": network_map(context, number, show_addresses),
            "elements": [element_view(element, incident, state, clean) for element in incident["elements"]],
            "conclusions": conclusions, "historique": history(context, number, clean),
            "version": len(context["lignes_brutes"][number])}


# ---------- L'assistant ----------
def group_reminders(reminders):
    """« cas_61 : l'IA a répondu incertain » et la même phrase pour cas_21 : une seule ligne pour les deux."""
    cases_by_text = {}
    for reminder in reminders:
        match = re.match(r"(cas_\d+) : (.*)", reminder)
        case, text = (match.group(1), match.group(2)) if match else ("", reminder)
        cases_by_text.setdefault(text, []).append(case)
    lines = []
    for text, cases in cases_by_text.items():
        lines.append(text if cases == [""] else ", ".join(cases) + " : " + text)
    return lines


def exchange_view(exchange, context, show_addresses, where_to_click):
    """Une question et sa réponse. Les textes gardés sont masqués : les adresses reviennent seulement si on les demande."""
    def clean(text):
        if show_addresses:
            return restore_text(text, context["noms"], exchange["adresses_inconnues"])
        return text

    shown = {"cas": exchange["cas_ouvert"] or "", "question": clean(exchange["question"]), "panne": exchange["panne"],
             "type": "", "texte": "", "problemes": [], "rappels": [], "preuves": [], "outils": [], "ou_cliquer": "",
             "cout": format(exchange["cout_dollars"], ".4f").replace(".", ","), "appels": exchange["appels"],
             "secondes": format(exchange["secondes"], ".1f").replace(".", ",")}
    answer = exchange["reponse"]
    if answer is None:
        return shown
    shown["type"] = answer["type_reponse"]
    shown["texte"] = french_numbers(clean(answer["texte"]))
    shown["problemes"] = [clean(problem) for problem in exchange["problemes"]]
    shown["rappels"] = [clean(reminder) for reminder in group_reminders(exchange["rappels"])]
    for proof in answer["preuves"]:
        shown["preuves"].append({"cas": proof["cas"] or "tous les cas", "champ": proof["champ"].replace("_", " "),
                                 "valeur": clean(proof["valeur"])})
    for tool in exchange["outils"]:
        arguments = ", ".join([name + " = " + str(value) for name, value in tool["arguments"].items()])
        shown["outils"].append(tool["outil"] + " (" + clean(arguments) + ")")
    if answer["type_reponse"] == "refus":
        shown["ou_cliquer"] = where_to_click
    return shown


def screen_context(arrived, rows, n_damaged):
    """Le contexte de l'assistant (cas arrivés seulement), plus les lignes du journal telles qu'elles sont écrites."""
    context = assistant_tools.build_context(arrived, rows, assistant_tools.load_facts(), n_damaged)
    context["lignes_brutes"] = {}
    for incident in arrived:
        context["lignes_brutes"][incident["numero"]] = [row for row in rows if row["incident"] == incident["id"]]
    return context
