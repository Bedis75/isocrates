"""Interface web de l'analyste. À lancer depuis la racine du projet :

    python src/isocrates/web/server.py          puis ouvrir http://localhost:8600

Le serveur lit le rejeu et le journal, calcule l'état de chaque cas et enregistre les décisions avec les mêmes règles
que l'écran Streamlit (isocrates.app.logic). La page n'a aucune règle : elle affiche et elle demande.

Trois protections, expliquées dans JOURNAL.md (étape 29) :
1. le serveur écoute seulement sur cet ordinateur, et refuse une demande venue d'une autre page web ;
2. il n'envoie jamais un cas pas encore arrivé, la vraie étiquette, la clé, un chemin ou une trace d'erreur ;
3. une décision est refusée si elle est interdite, ou si la page était en retard sur le journal.
"""
import sys
import threading
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # dossier src

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from isocrates.app import logic
from isocrates.web import view

PORT = 8600
STATIC_DIR = Path(__file__).parent / "static"
ALLOWED_HOSTS = ["127.0.0.1:" + str(PORT), "localhost:" + str(PORT)]
MAX_BODY = 8000          # octets, largement assez pour une question ou un commentaire
KEPT_ON_SCREEN = 20      # échanges montrés au plus
NOT_READY = ("Les données de l'écran ne sont pas prêtes. Lancez d'abord prepare_replay.py, puis prepare_assistant.py "
             "(voir README.md).")
CASE_NUMBER = r"^cas_\d{2}$"
HEADERS = {
    # Seuls les fichiers de ce serveur sont acceptés : ni script en ligne, ni ressource d'internet
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
                               "connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

# Mémoire du serveur, perdue quand il s'arrête. « arrives » : None = tous les cas, sinon le nombre de cas arrivés
session = {"arrives": None, "echanges": []}
write_lock = threading.Lock()      # une seule décision (ou un seul pas du rejeu) à la fois
question_lock = threading.Lock()   # une seule question à la fois : un double clic ne paie pas deux fois

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


# ---------- Demandes acceptées ----------
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)   # un champ inconnu ou d'un autre type est refusé


class Decision(Strict):
    cas: str = Field(pattern=CASE_NUMBER)
    genre: Literal["action", "vérification", "conclusion"]
    cle: str = Field(pattern=r"^(E\d{1,2})?$")
    choix: str = Field(min_length=1, max_length=40)
    commentaire: str = Field(default="", max_length=500)
    version: int = Field(ge=0)   # nombre de décisions du cas quand la page l'a affiché


class Replay(Strict):
    action: Literal["commencer", "suivant", "tout"]


class Question(Strict):
    question: str = Field(min_length=1, max_length=500)
    cas: str | None = Field(default=None, pattern=CASE_NUMBER)


# ---------- Protection de chaque demande ----------
def request_problem(request):
    """(code, message) si la demande doit être refusée, sinon None."""
    # Host : bloque un site qui ferait passer son nom pour cet ordinateur (« DNS rebinding »)
    host = request.headers.get("host", "")
    if host not in ALLOWED_HOSTS:
        return 403, "Adresse refusée : ouvrez http://localhost:" + str(PORT) + "."
    # Origin : le navigateur y écrit le site qui fait la demande, et ce site ne peut pas le changer
    origin = request.headers.get("origin")
    if origin is not None and origin != "http://" + host:
        return 403, "Demande venue d'un autre site : refusée."
    if request.headers.get("sec-fetch-site") in ["cross-site", "same-site"] and request.url.path.startswith("/api/"):
        return 403, "Demande venue d'un autre site : refusée."
    if request.method != "POST":
        return None
    if origin is None:
        return 403, "Demande sans origine : refusée."
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return 415, "Seul le format JSON est accepté."
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        return 411, "Taille de la demande inconnue."
    if int(length) > MAX_BODY:
        return 413, "Demande trop longue."
    return None


@app.middleware("http")
async def protect(request: Request, call_next):
    """Passe avant et après chaque demande. Une erreur imprévue donne un message simple, jamais une trace."""
    problem = request_problem(request)
    if problem is not None:
        response = JSONResponse({"message": problem[1]}, status_code=problem[0])
    else:
        try:
            response = await call_next(request)
        except Exception as error:
            print("Erreur imprévue :", type(error).__name__)   # dans le terminal seulement
            response = JSONResponse({"message": "Erreur du serveur. Rien n'a été enregistré."}, status_code=500)
    for name, value in HEADERS.items():
        response.headers[name] = value
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    return JSONResponse({"message": "Demande incorrecte : champ manquant, inconnu ou trop long."}, status_code=422)


@app.exception_handler(HTTPException)
async def refused_request(request, error):
    return JSONResponse({"message": str(error.detail)}, status_code=error.status_code)


# ---------- Lecture ----------
def load_screen():
    """(contexte des cas ARRIVÉS, tout est arrivé ?). Relu à chaque demande : l'écran suit toujours le journal."""
    try:
        incidents = logic.load_replay()["incidents"]
        arrived = incidents
        if session["arrives"] is not None:
            arrived = incidents[:session["arrives"]]   # le futur s'arrête ici : la suite du code ne le voit jamais
        rows, n_damaged = logic.read_journal()
        return view.screen_context(arrived, rows, n_damaged), len(arrived) == len(incidents)
    except (OSError, ValueError, KeyError):
        raise HTTPException(503, NOT_READY)


def check_arrived(context, number):
    """Le même message pour un cas inconnu et un cas futur : la page n'apprend rien sur la suite."""
    if number not in context["cas"]:
        raise HTTPException(404, "Ce cas n'existe pas, ou il n'est pas encore arrivé.")


def screen_state():
    """La frise, la liste et les bandeaux."""
    context, finished = load_screen()
    lines, filters = view.case_list(context)
    journal = ""
    if logic.JOURNAL_FILE != logic.REAL_JOURNAL_FILE:
        journal = logic.JOURNAL_FILE.name   # le nom seulement, pas le chemin
    last = list(context["cas"].values())[-1]
    day, time = view.day_and_time(last["debut_utc"])
    return {"cas": lines, "filtres": filters, "frise": view.TIMELINE, "nb_arrives": len(lines), "fini": finished,
            "dernier": day + " à " + time[:5] + " UTC", "dernier_cas": last["numero"], "journal_de_demo": journal,
            "lignes_abimees": context["lignes_abimees"]}


@app.get("/api/etat")
def get_state():
    return screen_state()


@app.get("/api/cas/{number}")
def get_case(number: str, adresses: bool = False):
    context, _ = load_screen()
    check_arrived(context, number)
    return view.case_view(context, number, adresses)


# ---------- Rejeu ----------
@app.post("/api/rejeu")
def move_replay(order: Replay):
    """La position du rejeu est gardée ici, pas dans la page : la page ne peut donc pas demander le futur."""
    with write_lock:
        if order.action == "commencer":
            session["arrives"] = 1
        elif order.action == "tout":
            session["arrives"] = None
        elif session["arrives"] is not None:
            session["arrives"] = session["arrives"] + 1
        state = screen_state()
        if state["fini"]:
            session["arrives"] = None
        return state


# ---------- Décisions ----------
@app.post("/api/decisions")
def post_decision(decision: Decision, adresses: bool = False):
    """Enregistre une décision avec logic.record_decision : le seul chemin d'écriture, le même que Streamlit."""
    with write_lock:   # lire l'état puis écrire, sans qu'un autre onglet passe entre les deux
        context, _ = load_screen()
        check_arrived(context, decision.cas)
        if decision.version != len(context["lignes_brutes"][decision.cas]):
            raise HTTPException(409, "Ce cas a changé dans un autre onglet. L'écran est mis à jour : relisez, puis décidez.")
        try:
            logic.record_decision(context["cas"][decision.cas], decision.genre, decision.cle, decision.choix,
                                  decision.commentaire)
        except logic.DecisionRefused as error:
            raise HTTPException(403, "Refusé. " + str(error))
        except OSError:
            raise HTTPException(500, "Décision NON enregistrée : le journal ne peut pas être écrit.")
        context, _ = load_screen()
        return view.case_view(context, decision.cas, adresses)


# ---------- Assistant ----------
def visible_exchanges(show_addresses):
    """Les échanges à montrer. Si le rejeu est revenu en arrière, un échange « du futur » est caché."""
    if len(session["echanges"]) == 0:
        return []
    from isocrates.app import assistant   # chargé seulement ici : le serveur démarre sans le client du LLM

    context, _ = load_screen()
    shown = []
    for exchange in session["echanges"]:
        if exchange["nb_cas_arrives"] <= len(context["cas"]):
            shown.append(view.exchange_view(exchange, context, show_addresses, assistant.WHERE_TO_CLICK))
    return shown[-KEPT_ON_SCREEN:]


@app.get("/api/questions")
def get_questions(adresses: bool = False):
    return {"echanges": visible_exchanges(adresses)}


@app.post("/api/questions")
def post_question(demand: Question, adresses: bool = False):
    """Pose une question. Le cas ouvert est celui envoyé avec la question, même si l'analyste en change pendant l'attente.

    assistant.ask n'importe rien qui puisse écrire une décision, et transforme toute panne en message."""
    if demand.question.strip() == "":
        raise HTTPException(422, "La question est vide.")
    if not question_lock.acquire(blocking=False):
        raise HTTPException(409, "Une question est déjà en cours. Attendez sa réponse.")
    try:
        from isocrates.app import assistant

        context, _ = load_screen()
        if demand.cas is not None:
            check_arrived(context, demand.cas)
        exchange = assistant.ask(context, demand.question, demand.cas, session["echanges"])
        session["echanges"].append(exchange)
        saved = True
        try:
            assistant.save_exchange(exchange, logic.questions_file())
        except OSError:
            saved = False
        return {"echanges": visible_exchanges(adresses), "question_gardee": saved}
    finally:
        question_lock.release()


# ---------- Page ----------
@app.get("/")
def page():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    print("ISOCRATES : ouvrez http://localhost:" + str(PORT) + "   (Ctrl+C pour arrêter)")
    if logic.JOURNAL_FILE != logic.REAL_JOURNAL_FILE:
        print("Journal de démonstration :", logic.JOURNAL_FILE.name)
    # 127.0.0.1 : aucun autre ordinateur du réseau ne peut se connecter
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning", server_header=False)
