"""La zone de questions de l'écran. Affichage seulement : la boucle est dans assistant.py, les outils dans assistant_tools.py.

Le client du LLM est chargé seulement quand une question est posée. Sans clé, sans internet ou sans budget,
le reste de l'écran marche donc comme avant. Tous les textes du LLM passent par st.text (ni HTML, ni lien).
"""
import streamlit as st

from isocrates.app import assistant_tools

EXAMPLES = ["Pourquoi ce cas est-il urgent ?",
            "Est-ce que j'ai déjà vu un cas pareil, et qu'est-ce que j'avais décidé ?",
            "Quels cas attendent encore une décision ?",
            "Qu'est-ce qui manque pour être sûr sur ce cas ?"]


def use_example(example):
    """Bouton d'exemple : la question est écrite dans la zone et posée tout de suite."""
    st.session_state["assistant_question"] = example
    st.session_state["assistant_a_poser"] = example


def show_exchange(exchange, context, assistant):
    """Une question et sa réponse. Les avertissements du code sont AVANT le texte du LLM."""
    def shown(text):
        return assistant.display_text(text, context)

    asked_on = exchange["cas_ouvert"] or "aucun cas ouvert"
    st.text("Question posée sur " + asked_on + " : " + shown(exchange["question"]))
    if exchange["panne"] != "":
        st.error("Assistant indisponible : " + exchange["panne"] + " Le reste de l'écran marche normalement.")
        return
    if len(exchange["problemes"]) > 0:
        st.error("Attention, réponse à ne pas croire sans vérifier. Le contrôle automatique a trouvé : "
                 + shown(" ; ".join(exchange["problemes"])))
    answer = exchange["reponse"]
    if answer["type_reponse"] == assistant.UNKNOWN:
        st.info("L'assistant ne sait pas répondre avec les données qu'il a.")
    if answer["type_reponse"] == assistant.REFUSAL:
        st.info("L'assistant ne décide pas et n'agit pas. " + assistant.WHERE_TO_CLICK)
    st.text(shown(answer["texte"]))
    for reminder in exchange["rappels"]:
        st.warning("Rappel ajouté par le code. " + shown(reminder))

    with st.expander("Preuves, outils utilisés et coût"):
        for evidence in answer["preuves"]:
            st.text("• " + shown((evidence["cas"] or "tous les cas") + " · " + evidence["champ"] + " : " + evidence["valeur"]))
        for tool in exchange["outils"]:
            arguments = ", ".join([name + " = " + str(value) for name, value in tool["arguments"].items()])
            st.text("Outil : " + tool["outil"] + " (" + shown(arguments) + ")")
        st.text("Coût : " + format(exchange["cout_dollars"], ".4f") + " $ · " + str(exchange["appels"]) + " appel(s) au LLM · "
                + str(round(exchange["secondes"], 1)) + " s (0 $ si la même question avait déjà été posée)")


def show_assistant(arrived, rows, n_damaged, incident, questions_file):
    """La zone entière. arrived : les cas déjà arrivés seulement. rows : le journal, déjà lu par l'interface."""
    st.subheader("Assistant : poser une question")
    st.caption("Il lit les cas et tes décisions, puis répond avec ses preuves. Il peut se tromper. Il ne décide rien, "
               "n'approuve rien et ne bloque rien. Ta question part vers le LLM, sans les adresses IP.")
    try:
        facts = assistant_tools.load_facts()
        context = assistant_tools.build_context(arrived, rows, facts, n_damaged)
    except (OSError, ValueError, KeyError):
        st.info("Assistant pas encore prêt. Lance d'abord : python src/isocrates/app/prepare_assistant.py")
        return
    columns = st.columns(2)   # 2 par ligne : sur 4 colonnes, les phrases sont coupées
    for position, example in enumerate(EXAMPLES):
        columns[position % 2].button(example, key="exemple_" + str(position), on_click=use_example, args=(example,))
    with st.form("form_assistant"):
        question = st.text_input("Ta question", key="assistant_question", max_chars=500)
        submitted = st.form_submit_button("Demander", key="assistant_demander")

    to_ask = st.session_state.pop("assistant_a_poser", "")
    if submitted:
        to_ask = question.strip()
    history = st.session_state.setdefault("assistant_echanges", [])
    if to_ask == "" and len(history) == 0:
        return

    from isocrates.app import assistant   # chargé ici : l'écran démarre sans le client du LLM
    if to_ask != "":
        open_case = None
        if incident is not None:
            open_case = incident["numero"]
        with st.spinner("L'assistant cherche dans les cas..."):
            exchange = assistant.ask(context, to_ask, open_case, history)
        history.append(exchange)
        try:
            assistant.save_exchange(exchange, questions_file)
        except OSError:
            st.warning("La question n'a pas pu être gardée dans le journal des questions.")

    visible = assistant.usable_history(history, len(arrived))
    if history[-1]["panne"] != "":
        visible = [history[-1]]
    if len(visible) == 0:
        return
    for exchange in history:   # une adresse tapée avant doit rester lisible
        context["inconnues"].update(exchange["adresses_inconnues"])
    show_exchange(visible[-1], context, assistant)
    if len(visible) > 1:
        with st.expander("Échanges précédents"):
            for exchange in reversed(visible[:-1]):
                st.text(assistant.display_text(exchange["question"], context))
                if len(exchange["problemes"]) > 0:
                    st.error("Réponse à ne pas croire sans vérifier.")
                st.text(assistant.display_text(exchange["reponse"]["texte"], context))
