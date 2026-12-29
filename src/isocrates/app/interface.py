"""Interface de l'analyste (Streamlit). Affichage seulement : toutes les règles sont dans logic.py.

À lancer depuis la racine du projet :
    streamlit run src/isocrates/app/interface.py

Elle lit data/app/rejeu.json : aucun appel au LLM, ni clé ni internet. Seule exception : l'assistant
(assistant_screen.py), quand l'analyste pose une question.
Les textes écrits par le LLM passent toujours par st.text : ni HTML, ni Markdown, ni image, ni lien.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dossier src

import pandas as pd
import streamlit as st

from isocrates.app import logic
from isocrates.app.assistant_screen import show_assistant

STATUS_TEXT = {"attaque": "attaque", "incertain": "incertain", "fausse_alerte": "fausse alerte"}


# ---------- Petites fonctions d'affichage ----------
def neutral(text):
    """Le texte sans les identifiants d'origine : seuls les numéros neutres (cas_01...) sont montrés."""
    return logic.hide_ids(text, st.session_state["numeros"])


def show_text(text):
    """Un texte du rapport, en texte simple."""
    st.text(neutral(text))


def show_llm_list(texts):
    """Une liste de phrases du LLM, en texte simple."""
    for text in texts:
        show_text("• " + text)


def save(incident, kind, key, choice, comment):
    """Enregistre une décision, puis recharge la page. Un refus est affiché, et rien n'est écrit."""
    try:
        logic.record_decision(incident, kind, key, choice, comment)
        st.session_state["message"] = ("ok", "Enregistré pour " + incident["numero"] + " : " + choice)
    except logic.DecisionRefused as error:
        st.session_state["message"] = ("refus", "Refusé : " + str(error))
    except OSError as error:
        st.session_state["message"] = ("refus", "Décision NON enregistrée, écriture impossible : " + str(error))
    st.rerun()


def show_last_message():
    """Résultat du dernier clic, montré une seule fois."""
    if "message" in st.session_state:
        kind, text = st.session_state.pop("message")
        if kind == "ok":
            st.success(text)
        else:
            st.error(text)


def widget_key(name, incident, key, rows):
    """Nom unique d'un champ. Il change à chaque décision enregistrée : le champ repart alors à zéro."""
    n_rows = 0
    for row in rows:
        if row["incident"] == incident["id"] and row["cle"] == key:
            n_rows += 1
    return name + "_" + incident["numero"] + "_" + key + "_" + str(n_rows)


# ---------- Rejeu ----------
def next_incident(n_total):
    """Bouton « incident suivant » : un incident de plus est arrivé."""
    st.session_state["arrives"] = min(st.session_state["arrives"] + 1, n_total)


def choose_arrived(incidents):
    """Mode rejeu : garde seulement les incidents déjà arrivés."""
    if not st.sidebar.toggle("Mode rejeu : faire arriver les incidents un par un", key="mode_rejeu"):
        return incidents
    if "arrives" not in st.session_state:
        st.session_state["arrives"] = 1
    st.sidebar.slider("Incidents arrivés", 1, len(incidents), key="arrives")
    st.sidebar.button("Incident suivant", on_click=next_incident, args=(len(incidents),), key="suivant",
                      disabled=st.session_state["arrives"] == len(incidents))
    arrived = incidents[:st.session_state["arrives"]]
    last = arrived[-1]
    st.sidebar.info("Dernier arrivé : " + last["numero"] + ", le " + last["debut_utc"] + " UTC")
    return arrived


# ---------- Liste ----------
def choose_incident(incidents, states):
    """Filtre, tableau par priorité et choix d'un incident. Renvoie None si la liste est vide."""
    filter_name = st.sidebar.radio("Montrer", logic.FILTERS, key="filtre")
    shown = []
    for incident in logic.sort_by_priority(incidents):
        if logic.matches_filter(incident, states[incident["id"]], filter_name):
            shown.append(incident)
    st.subheader(filter_name + " : " + str(len(shown)) + " incident(s)")
    if len(shown) == 0:
        st.info("Aucun incident dans cette liste.")
        return None

    table = []
    labels = {}
    for incident in shown:
        decision = STATUS_TEXT[incident["rapport"]["decision"]]
        conclusion = states[incident["id"]]["conclusion"]
        table.append({"rang": incident["rang"], "incident": incident["numero"], "début (UTC)": incident["debut_utc"],
                      "Enquêteur": decision, "RF (non vérifié)": incident["rf"]["etiquette"],
                      "panne": "oui" if len(incident["rapport"]["pannes"]) > 0 else "",
                      "conclusion de l'analyste": conclusion})
        labels[incident["numero"]] = "rang " + str(incident["rang"]) + " · " + incident["numero"] + " · " + decision
    st.dataframe(pd.DataFrame(table), hide_index=True, height=250)

    def label(number):
        return labels[number]

    chosen = st.selectbox("Incident à ouvrir", list(labels), format_func=label, key="incident_choisi")
    for incident in shown:
        if incident["numero"] == chosen:
            return incident
    return None


# ---------- Rapport ----------
def show_report(incident):
    """Le rapport complet. Les pannes et les avertissements sont en premier."""
    report = incident["rapport"]
    st.header(incident["numero"])
    if len(report["pannes"]) > 0:
        st.error("Panne pendant l'analyse : ce rapport est incomplet.")
        show_llm_list(report["pannes"])
    if len(report["avertissements"]) > 0:
        st.warning("Avertissements : à contrôler avant de décider.")
        show_llm_list(report["avertissements"])

    left, middle, right = st.columns(3)
    left.metric("Décision de l'Enquêteur", STATUS_TEXT[report["decision"]])
    middle.metric("Confiance", report["confiance"])
    right.metric("Rang de priorité", str(incident["rang"]))
    st.caption("Début : " + incident["debut_utc"] + " UTC · coût du LLM : " + str(round(incident["cout_dollars"], 4))
               + " $ · le rang est calculé sur tous les incidents de val (1 = à lire en premier).")

    st.markdown("**Résumé** (écrit par le LLM)")
    show_text(report["resume"])
    st.markdown("**Preuves**")
    show_llm_list(report["preuves"])

    st.markdown("**Technique ATT&CK**")
    technique = report["technique"]
    if technique is None:
        st.text("Aucune : l'Enquêteur a écarté cet incident.")
    elif technique["id"] is None:
        st.text("Incertaine.")
    else:
        st.text(technique["id"] + " · " + technique["nom"])

    st.markdown("**Étiquette du Random Forest : NON VÉRIFIÉE**")
    st.text(incident["rf"]["etiquette"] + " (" + str(incident["rf"]["part_pct"]) + " % des flux). "
            + "C'est un indice, pas une preuve : le RF se trompe souvent de nom.")
    st.markdown("**Ce qui manque**")
    show_text(report["manque"])
    if report["note_d3fend"] != "":
        show_text(report["note_d3fend"])


# ---------- Décisions ----------
def show_check(incident, element, state, rows):
    """Une vérification : l'analyste la fait lui-même, puis note le résultat."""
    current = state["choix"].get(element["cle"], logic.NOT_DONE)
    results = logic.CHOICES[logic.CHECK]
    with st.form("form_" + incident["numero"] + "_" + element["cle"]):
        st.markdown("**" + element["nom"] + "**")
        if element["origine"] == logic.BY_CODE:
            st.caption("Ajoutée par le code de l'interface, pas par les agents.")
        show_text(element["explication"])
        st.text("Résultat enregistré : " + current)
        result = st.radio("Résultat", results, index=results.index(current), horizontal=True,
                          key=widget_key("resultat", incident, element["cle"], rows))
        comment = st.text_input("Commentaire (facultatif)", key=widget_key("commentaire", incident, element["cle"], rows))
        if st.form_submit_button("Enregistrer le résultat", key="enregistrer_" + incident["numero"] + "_" + element["cle"]):
            save(incident, logic.CHECK, element["cle"], result, comment)


def show_action(incident, element, state, rows):
    """Une action proposée : Approuver ou Rejeter. Le vrai contrôle est dans logic.record_decision."""
    current = state["choix"].get(element["cle"], "en attente")
    problem = ""
    if element["a_confirmer"]:
        problem = logic.approval_problem(incident, state["choix"], state["conclusion"])
    blocked = problem != ""
    with st.form("form_" + incident["numero"] + "_" + element["cle"]):
        st.markdown("**" + element["id"] + " · " + element["nom"] + "** (" + element["type"] + ")")
        if element["origine"] == logic.BY_CODE:
            st.caption("Ajoutée par le code de l'interface, pas par les agents.")
        show_text(element["explication"])
        if blocked:
            effect = "Cette action change le système, mais elle ne freine pas l'attaque en cours."
            if element["freine"]:
                effect = "Cette action freine le trafic ou coupe un accès."
            st.warning(effect + " À confirmer avant : " + problem)
        if current == logic.SUSPENDED:
            st.error("Approbation suspendue : les vérifications ou la conclusion ont changé depuis. "
                     "Il faudra approuver de nouveau.")
        st.text("Décision enregistrée : " + current)
        comment = st.text_input("Commentaire (facultatif)", key=widget_key("commentaire", incident, element["cle"], rows))
        left, right = st.columns(2)
        approve = left.form_submit_button("Approuver", disabled=blocked,
                                          key="approuver_" + incident["numero"] + "_" + element["cle"])
        reject = right.form_submit_button("Rejeter", key="rejeter_" + incident["numero"] + "_" + element["cle"])
    if approve:
        save(incident, logic.ACTION, element["cle"], logic.APPROVED, comment)
    if reject:
        save(incident, logic.ACTION, element["cle"], logic.REJECTED, comment)


def show_conclusion(incident, state, rows):
    """La conclusion de l'analyste. L'incident passe alors dans « Traités »."""
    with st.form("form_conclusion_" + incident["numero"]):
        if state["conclusion"] != "":
            st.text("Conclusion enregistrée : " + state["conclusion"])
        choice = st.radio("Conclusion", logic.CONCLUSIONS, index=None, horizontal=True,
                          key=widget_key("conclusion", incident, "", rows))
        st.caption("« Fausse alerte » suspend les approbations déjà données aux actions à confirmer.")
        comment = st.text_input("Commentaire (facultatif)", key=widget_key("commentaire", incident, "", rows))
        submitted = st.form_submit_button("Enregistrer la conclusion", key="conclure_" + incident["numero"])
    if submitted and choice is None:
        st.error("Choisis d'abord une conclusion.")
    elif submitted:
        save(incident, logic.CONCLUSION, "", choice, comment)


def show_decisions(incident, state, rows):
    """Vérifications d'abord, puis actions, puis conclusion."""
    checks = []
    actions = []
    for element in incident["elements"]:
        if element["genre"] == logic.CHECK:
            checks.append(element)
        else:
            actions.append(element)
    if incident["note_du_code"] != "":
        st.info(neutral(incident["note_du_code"]))

    st.subheader("1. Vérifications à faire")
    if len(checks) == 0:
        st.text("Aucune vérification proposée.")
    for element in checks:
        show_check(incident, element, state, rows)

    st.subheader("2. Actions proposées")
    st.caption("Approuver note seulement ton accord : le système n'exécute rien.")
    if len(actions) == 0:
        st.text("Aucune action proposée.")
    for element in actions:
        show_action(incident, element, state, rows)

    st.subheader("3. Conclusion sur l'incident")
    show_conclusion(incident, state, rows)


def show_history(rows, incident):
    """Le journal, du plus récent au plus ancien."""
    st.subheader("Historique des décisions")
    only_this = False
    if incident is not None:
        only_this = st.checkbox("Seulement cet incident", value=True, key="historique_incident")
    shown = []
    for row in reversed(rows):
        if not only_this or row["incident"] == incident["id"]:
            line = {}
            for field in logic.FIELDS:   # « incident », mais aussi le texte de l'action et le commentaire
                line[field] = neutral(row[field])
            shown.append(line)
    if len(shown) == 0:
        st.text("Aucune décision enregistrée.")
        return
    st.dataframe(pd.DataFrame(shown), hide_index=True)


# ---------- Page ----------
def main():
    st.set_page_config(page_title="ISOCRATES", layout="wide")
    st.title("ISOCRATES · interface de l'analyste")
    st.warning("Aucune action n'est exécutée par le système. Il propose, tu décides, et ta décision est seulement notée.")
    try:
        replay = logic.load_replay()
    except (OSError, ValueError):
        st.error("Fichier de rejeu absent ou illisible. Lance d'abord : python src/isocrates/app/prepare_replay.py")
        return
    incidents = replay["incidents"]
    st.session_state["numeros"] = logic.neutral_numbers(incidents)
    st.info("Ceci est un rejeu de " + str(len(incidents)) + " incidents choisis parmi les " + str(replay["nb_incidents_val"])
            + " incidents de val. Ce n'est pas une vraie journée complète.")

    if logic.JOURNAL_FILE != logic.REAL_JOURNAL_FILE:
        st.warning("Journal de démonstration : " + logic.JOURNAL_FILE.name + ". Ce ne sont pas tes vraies décisions.")
    rows, n_damaged = logic.read_journal()
    if n_damaged > 0:
        st.error(str(n_damaged) + " ligne(s) abîmée(s) dans le journal des décisions, ignorée(s) mais pas effacée(s). "
                 "Contrôle l'historique : une décision peut manquer.")
    states = {}
    for incident in incidents:
        states[incident["id"]] = logic.compute_state(incident, rows)

    show_last_message()
    arrived = choose_arrived(incidents)
    incident = choose_incident(arrived, states)
    show_assistant(arrived, rows, n_damaged, incident, logic.questions_file())
    if incident is not None:
        left, right = st.columns(2)
        with left:
            show_report(incident)
        with right:
            show_decisions(incident, states[incident["id"]], rows)
    show_history(rows, incident)


main()
